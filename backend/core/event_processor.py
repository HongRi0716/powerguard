# Event processing and alerting module

import logging
import supervision as sv
from typing import Dict, List, Any, Optional, Set
import time
import yaml
import os

# Import ZoneMonitor type for type hinting
from core.zone_monitor import ZoneMonitor

# Import necessary types from other modules if needed for type hinting
# from models.face.face_recognizer import FACE_ID_UNKNOWN, FACE_ID_UNAUTHORIZED
# For simplicity, redefine here or import properly later
FACE_ID_UNKNOWN = "Unknown"
FACE_ID_UNAUTHORIZED = "Unauthorized"

logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s - %(levelname)s - %(message)s')

# --- Event/Alert Structure ---
# Using a simple dictionary structure for now
# Can be replaced with a dedicated class later
EventData = Dict[str, Any]

# --- Alert Levels (Example) ---
ALERT_LEVEL_INFO = "INFO"
ALERT_LEVEL_WARN = "WARN"
ALERT_LEVEL_CRITICAL = "CRITICAL"


class EventProcessor:
    """Processes detections to generate events and alerts based on rules."""

    def __init__(self, alert_config_path: str, zone_monitor: ZoneMonitor):
        """
        Initializes the Event Processor.

        Args:
            alert_config_path (str): Path to the YAML file defining alert rules.
                                     Example format:
                                     ```yaml
                                     rules:
                                       - name: "Unauthorized Entry Restricted Zone"
                                         conditions:
                                           zone_type: "restricted"
                                           face_id: ["Unauthorized", "Unknown"] # Trigger if face is either
                                         alert_level: CRITICAL
                                         message: "Unauthorized person (Track {tracker_id}) entered restricted zone '{zone_name}'."
                                       - name: "Authorized Entry Work Zone"
                                         conditions:
                                           zone_type: "work"
                                           face_id: "!Unauthorized&!Unknown" # Example: Not Unauthorized AND Not Unknown
                                         alert_level: INFO
                                         message: "Authorized person (Track {tracker_id}, ID: {face_id}) entered work zone '{zone_name}'."
                                     ```
            zone_monitor (ZoneMonitor): Initialized ZoneMonitor instance.
        """
        self.alert_config_path = alert_config_path
        self.zone_monitor = zone_monitor  # Store the ZoneMonitor instance
        # Retrieve zone types from the monitor if needed (e.g., for _create_event)
        self.zone_types = zone_monitor.get_zone_types() if zone_monitor else {}
        self.alert_rules = self._load_alert_rules()

        # State: Keep track of which tracker_id is currently in which zone_name
        # Format: {tracker_id: set(zone_name_1, zone_name_2, ...)}
        self.tracker_zone_state: Dict[int, Set[str]] = {}
        # Store authorization status per zone for tracks currently in them
        # Format: {tracker_id: {zone_name: is_authorized, ...}}
        self.tracker_auth_state: Dict[int, Dict[str, bool]] = {}

        # State: Track active alerts to avoid spamming (e.g., for continuous violations)
        # Format: { (tracker_id, rule_name, zone_name) : timestamp_of_last_alert }
        # We might need more sophisticated debouncing/cooldown later.
        self.active_alerts: Dict[tuple, float] = {}
        # Example: Only alert for same rule/track/zone every 10s
        self.alert_cooldown_seconds = 10

        logging.info(
            f"EventProcessor initialized. Loaded {len(self.alert_rules)} alert rules.")

    def _load_alert_rules(self):
        """Loads alert rules from the YAML configuration file."""
        rules = []
        if not os.path.exists(self.alert_config_path):
            logging.error(
                f"Alert configuration file not found: '{self.alert_config_path}'. No rules loaded.")
            return rules

        try:
            with open(self.alert_config_path, 'r') as f:
                config_data = yaml.safe_load(f)

            if config_data and 'rules' in config_data:
                rules = config_data['rules']
                logging.info(
                    f"Loaded {len(rules)} alert rules from {self.alert_config_path}.")
            else:
                logging.warning(
                    f"Alert config file '{self.alert_config_path}' is empty or missing 'rules' key.")

        except yaml.YAMLError as e:
            logging.error(
                f"Error parsing alert configuration file '{self.alert_config_path}': {e}")
        except Exception as e:
            logging.exception(f"Unexpected error loading alert rules: {e}")

        return rules

    def process_detections(self, detections: sv.Detections) -> List[EventData]:
        """
        Compares current detections with previous state to generate zone entry/exit 
        events and trigger alerts based on rules.

        Args:
            detections (sv.Detections): Detections object with tracker_id, 
                                        and data fields 'face_id', 'zone_names'.

        Returns:
            List[EventData]: A list of generated events/alerts for this frame.
        """

        # Add check: If tracker_id is None or detections object is empty, return early
        if detections.tracker_id is None or len(detections) == 0:
            logging.debug(
                "EventProcessor received detections with no tracker_id or empty detections. Skipping.")
            # Update state for disappeared tracks even if current detections are invalid
            current_tracker_ids = set()
            disappeared_tracker_ids = set(
                self.tracker_zone_state.keys()) - current_tracker_ids
            for tracker_id in disappeared_tracker_ids:
                if tracker_id in self.tracker_zone_state:
                    del self.tracker_zone_state[tracker_id]
                if tracker_id in self.tracker_auth_state:
                    del self.tracker_auth_state[tracker_id]
                self._clear_active_alerts_for_track(tracker_id)
            return []  # Return empty list

        generated_events: List[EventData] = []
        current_tracker_ids = set(detections.tracker_id)
        new_tracker_zone_state: Dict[int, Set[str]] = {}
        new_tracker_auth_state: Dict[int, Dict[str, bool]] = {}

        # --- Iterate through current detections ---
        for i, tracker_id in enumerate(detections.tracker_id):
            # Safely get data, assuming defaults if missing
            current_zones_set = set(
                detections.data.get('zone_names', [])[i] or [])
            # Get the authorization status dictionary for this detection
            current_auth_status_dict = detections.data.get(
                'zone_authorization', [{}])[i] or {}
            face_id = detections.data.get(
                'face_id', [FACE_ID_UNKNOWN]*len(detections))[i] or FACE_ID_UNKNOWN
            bbox_xyxy = detections.xyxy[i] if detections.xyxy is not None else None
            # Get metadata (example: role)
            meta_role = detections.data.get(
                'meta_role', [None]*len(detections))[i]
            # Collect all relevant data for event creation
            detection_info = {
                'face_id': face_id,
                'bbox_xyxy': bbox_xyxy,
                'meta_role': meta_role
                # Add other meta_* fields here if needed by rules
            }

            new_tracker_zone_state[tracker_id] = current_zones_set
            # Store current auth status
            new_tracker_auth_state[tracker_id] = current_auth_status_dict
            previous_zones_set = self.tracker_zone_state.get(tracker_id, set())
            # previous_auth_status_dict = self.tracker_auth_state.get(tracker_id, {}) # Might need prev auth state later

            # 1. Detect Zone Entry Events
            entered_zones = current_zones_set - previous_zones_set
            for zone_name in entered_zones:
                is_authorized = current_auth_status_dict.get(
                    zone_name, False)  # Get auth status for this zone
                # Determine specific event type based on authorization
                event_type = "ZONE_ENTRY_AUTHORIZED" if is_authorized else "ZONE_ENTRY_UNAUTHORIZED"

                event_data = self._create_event(
                    tracker_id=tracker_id,
                    event_type=event_type,
                    zone_name=zone_name,
                    is_authorized=is_authorized,  # Add auth status to event data
                    detection_info=detection_info
                )
                generated_events.append(event_data)
                logging.info(
                    f"Event: Track {tracker_id} (Face: {face_id}) - {event_type} zone '{zone_name}'.")
                # Check rules for this entry event
                triggered_alerts = self._check_rules(event_data)
                generated_events.extend(triggered_alerts)

            # 2. Detect Zone Exit Events
            exited_zones = previous_zones_set - current_zones_set
            for zone_name in exited_zones:
                # Get authorization status from *previous* state if needed, but likely not critical for exit
                # For exit event, auth status might be less relevant, default to generic type
                event_type = "ZONE_EXIT"
                event_data = self._create_event(
                    tracker_id=tracker_id,
                    event_type=event_type,
                    zone_name=zone_name,
                    is_authorized=None,  # Indicate auth status not applicable or unknown for exit
                    detection_info=detection_info
                )
                generated_events.append(event_data)
                logging.info(
                    f"Event: Track {tracker_id} (Face: {face_id}) exited zone '{zone_name}'.")
                # Optionally check rules on exit too?
                # triggered_alerts = self._check_rules(event_data)
                # generated_events.extend(triggered_alerts)

            # 3. Check for ongoing violations (staying in zone)
            for zone_name in current_zones_set:
                is_authorized = current_auth_status_dict.get(zone_name, False)
                # Determine specific event type based on authorization
                event_type = "ZONE_STAY_AUTHORIZED" if is_authorized else "ZONE_STAY_UNAUTHORIZED"

                # Create a hypothetical "ZONE_STAY" event data to check rules
                stay_event_data = self._create_event(
                    tracker_id=tracker_id,
                    event_type=event_type,
                    zone_name=zone_name,
                    is_authorized=is_authorized,  # Add auth status
                    detection_info=detection_info
                )
                stay_alerts = self._check_rules(stay_event_data)
                generated_events.extend(stay_alerts)

        # --- Handle disappeared tracks ---
        disappeared_tracker_ids = set(
            self.tracker_zone_state.keys()) - current_tracker_ids
        for tracker_id in disappeared_tracker_ids:
            previous_zones = self.tracker_zone_state[tracker_id]
            # Generate exit events for all zones the track was previously in
            for zone_name in previous_zones:
                event_data = self._create_event(
                    tracker_id=tracker_id,
                    event_type="TRACK_LOST_EXIT",  # Custom type
                    zone_name=zone_name,
                    # For lost tracks, explicit defaults are better
                    detection_info={'face_id': FACE_ID_UNKNOWN,
                                    'bbox_xyxy': None, 'meta_role': None},
                    is_authorized=None  # Auth status unknown/irrelevant
                )
                generated_events.append(event_data)
                logging.info(
                    f"Event: Track {tracker_id} disappeared, implicitly exited zone '{zone_name}'.")
                # Clear any active alerts for this track
                self._clear_active_alerts_for_track(tracker_id)

            # Remove from state
            del self.tracker_zone_state[tracker_id]
            if tracker_id in self.tracker_auth_state:  # Clear auth state too
                del self.tracker_auth_state[tracker_id]

        # Update state for next frame
        self.tracker_zone_state = new_tracker_zone_state
        self.tracker_auth_state = new_tracker_auth_state  # Update auth state

        return generated_events

    def _create_event(self, tracker_id: int, event_type: str, detection_info: dict,
                      zone_name: Optional[str] = None, is_authorized: Optional[bool] = None,
                      alert_level: Optional[str] = None, message: Optional[str] = None) -> EventData:
        """Helper function to create a structured event dictionary from detection info."""
        bbox_xyxy = detection_info.get('bbox_xyxy')
        event = {
            "timestamp": time.time(),
            "tracker_id": tracker_id,
            "event_type": event_type,
            "zone_name": zone_name,
            "zone_type": self.zone_types.get(zone_name) if zone_name else None,
            "is_authorized": is_authorized,  # Add authorization status explicitly
            # Add all fields from detection_info
            **detection_info,  # Unpack face_id, meta_role, bbox_xyxy etc.
            # Convert bbox specifically if present
            "bbox_xyxy": bbox_xyxy.tolist() if bbox_xyxy is not None else None,
            "alert_level": alert_level,  # Will be None for basic events, set for alerts
            "message": message
        }
        # Remove original bbox_xyxy from unpacked dict if it exists to avoid duplicate keys (though dict update handles it)
        # event.pop('bbox_xyxy', None)
        return event

    def _check_rules(self, event_data: EventData) -> List[EventData]:
        """Checks the event against loaded rules and generates alerts if conditions match."""
        triggered_alerts = []
        if not self.alert_rules or not self.zone_monitor:
            return triggered_alerts

        tracker_id = event_data['tracker_id']
        # Can be None for non-zone events
        zone_name = event_data.get('zone_name')

        for rule in self.alert_rules:
            rule_name = rule.get('name', 'Unnamed Rule')
            conditions = rule.get('conditions', {})
            if self._conditions_met(event_data, conditions):
                # --- Cooldown Check ---
                alert_key = (tracker_id, rule_name, zone_name)
                last_alert_time = self.active_alerts.get(alert_key)
                now = time.time()
                # Get specific cooldown from rule, fallback to default
                cooldown = rule.get('cooldown', self.alert_cooldown_seconds)

                if last_alert_time and (now - last_alert_time < cooldown):
                    # Still in cooldown period, skip generating alert
                    continue
                # --- End Cooldown Check ---

                # Conditions met, create alert event
                alert_level = rule.get('alert_level', ALERT_LEVEL_INFO)
                message_template = rule.get(
                    'message', 'Alert triggered by rule: {rule_name}')

                # Format message using event data
                try:
                    # Filter event_data to only include simple types for formatting
                    format_data = {k: v for k, v in event_data.items() if isinstance(
                        v, (str, int, float, bool)) or v is None}
                    # Add rule name for formatting
                    format_data['rule_name'] = rule_name
                    message = message_template.format(**format_data)
                except KeyError as e:
                    logging.warning(
                        f"Missing key '{e}' in event_data for formatting message in rule '{rule_name}'. Template: {message_template}")
                    message = message_template  # Use unformatted message
                except Exception as fmt_e:
                    logging.error(
                        f"Error formatting message for rule '{rule_name}': {fmt_e}")
                    message = message_template

                alert_event = self._create_event(
                    tracker_id=tracker_id,
                    event_type="ALERT",  # Specific type for alerts
                    zone_name=zone_name,
                    is_authorized=event_data.get(
                        'is_authorized'),  # Carry over auth status
                    detection_info=event_data,  # Pass original event data fields
                    alert_level=alert_level,
                    message=message
                )
                # Add rule name to alert data
                alert_event['rule_name'] = rule_name
                triggered_alerts.append(alert_event)

                # Update last alert time for cooldown
                self.active_alerts[alert_key] = now

                # Log alerts prominently
                logging.warning(f"ALERT ({alert_level}): {message}")

        return triggered_alerts

    def _conditions_met(self, event_data: EventData, conditions: Dict[str, Any]) -> bool:
        """Checks if the event data satisfies all conditions defined in a rule."""
        for key, expected_value in conditions.items():
            actual_value = event_data.get(key)

            # Handle special cases or specific key logic first
            # Example: check for is_authorized boolean explicitly
            if key == "is_authorized":
                if not isinstance(expected_value, bool):
                    logging.warning(
                        f"Rule condition for 'is_authorized' expects boolean, got {type(expected_value)}. Skipping rule.")
                    return False
                # Compare actual (which might be None) with expected bool
                if actual_value != expected_value:
                    return False  # Condition not met
                continue  # Condition met, check next key

            # Generic comparison logic
            if isinstance(expected_value, list):
                # If expected is a list, check if actual value is in the list
                if actual_value not in expected_value:
                    return False  # Condition not met
            elif isinstance(expected_value, str) and expected_value.startswith('!'):
                # Handle negation (simple case: !value)
                negated_value = expected_value[1:]
                if actual_value == negated_value:
                    return False  # Condition not met
                # Handle combined negation (e.g., !Unauthorized&!Unknown) - Requires more complex parsing
                # Simple example for now: Check if value IS the negated value
                # TODO: Implement more robust condition parsing if needed
            else:
                # Direct comparison for other types
                if actual_value != expected_value:
                    return False  # Condition not met

        # If all conditions passed
        return True

    def _clear_active_alerts_for_track(self, tracker_id: int):
        """Removes active alert cooldowns associated with a specific tracker ID."""
        keys_to_remove = [
            key for key in self.active_alerts if key[0] == tracker_id]
        if keys_to_remove:
            logging.debug(
                f"Clearing active alerts for disappeared track ID {tracker_id}: {keys_to_remove}")
            for key in keys_to_remove:
                del self.active_alerts[key]

    def reset(self):
        """Resets the state of the event processor."""
        logging.info("Resetting EventProcessor state.")
        self.tracker_zone_state = {}
        self.active_alerts = {}
        self.tracker_auth_state = {}  # Reset auth state
        self.zone_types = self.zone_monitor.get_zone_types() if self.zone_monitor else {}
        self.alert_rules = self._load_alert_rules()
        logging.info("EventProcessor state reset.")


# Example Usage
if __name__ == '__main__':
    import os

    # --- Create Dummy Alert Config ---
    DUMMY_ALERT_CONFIG_PATH = "./temp_alert_config.yaml"
    dummy_alert_content = """
    rules:
      - name: "Unauthorized Restricted Entry"
        conditions:
          zone_type: "restricted"
          face_id: ["Unauthorized", "Unknown"]
          event_type: ["ZONE_ENTRY", "ZONE_STAY"]
        alert_level: CRITICAL
        message: "ALERT! Unauthorized person (Track {tracker_id}) in restricted zone '{zone_name}'."
      - name: "Known Person Safe Zone Entry"
        conditions:
          zone_type: "safe"
          face_id: "!Unauthorized&!Unknown"
          event_type: "ZONE_ENTRY"
        alert_level: INFO
        message: "Info: Known person {face_id} (Track {tracker_id}) entered safe zone '{zone_name}'."
      - name: "Any Restricted Exit"
        conditions:
          zone_type: "restricted"
          event_type: "ZONE_EXIT"
        alert_level: INFO
        message: "Info: Track {tracker_id} exited restricted zone '{zone_name}'."
    """
    try:
        with open(DUMMY_ALERT_CONFIG_PATH, 'w') as f:
            f.write(dummy_alert_content)
        print(f"Created dummy alert config: {DUMMY_ALERT_CONFIG_PATH}")

        # Dummy Zone Types (usually from ZoneMonitor)
        zone_types = {"RestrictedArea1": "restricted",
                      "SafeZone": "safe", "Corridor": "transit"}

        # --- Initialize EventProcessor ---
        event_processor = EventProcessor(
            alert_config_path=DUMMY_ALERT_CONFIG_PATH, zone_monitor=zone_types)
        print("EventProcessor initialized.")

        # --- Simulate Detections Over Time ---
        print("\n--- Simulating Detection Sequence ---")

        # Frame 1: Track 10 (Unknown) enters RestrictedArea1
        dets_f1 = sv.Detections(xyxy=np.array(
            [[1, 1, 1, 1]]), tracker_id=np.array([10]))
        dets_f1.data = {'face_id': [FACE_ID_UNKNOWN],
                        'zone_names': [["RestrictedArea1"]]}
        print("\nFrame 1: Track 10 (Unknown) enters RestrictedArea1")
        events_f1 = event_processor.process_detections(dets_f1)
        print("Generated Events/Alerts:", json.dumps(events_f1, indent=2))

        # Frame 2: Track 10 still in RestrictedArea1, Track 20 (Known) enters SafeZone
        dets_f2 = sv.Detections(xyxy=np.array(
            [[1, 1, 1, 1], [2, 2, 2, 2]]), tracker_id=np.array([10, 20]))
        dets_f2.data = {'face_id': [FACE_ID_UNKNOWN, "PersonA"], 'zone_names': [
            ["RestrictedArea1"], ["SafeZone"]]}
        print("\nFrame 2: Track 10 (Unknown) stays in Restricted, Track 20 (PersonA) enters SafeZone")
        events_f2 = event_processor.process_detections(dets_f2)
        print("Generated Events/Alerts:", json.dumps(events_f2, indent=2))

        # Frame 3: Track 10 (now identified as Unauthorized) stays in RestrictedArea1, Track 20 exits SafeZone
        dets_f3 = sv.Detections(xyxy=np.array(
            [[1, 1, 1, 1], [2, 2, 2, 2]]), tracker_id=np.array([10, 20]))
        dets_f3.data = {'face_id': [FACE_ID_UNAUTHORIZED, "PersonA"], 'zone_names': [
            ["RestrictedArea1"], []]}
        print("\nFrame 3: Track 10 (Unauthorized) stays in Restricted, Track 20 (PersonA) exits SafeZone")
        events_f3 = event_processor.process_detections(dets_f3)
        print("Generated Events/Alerts:", json.dumps(events_f3, indent=2))

        # Frame 4: Track 10 exits RestrictedArea1
        dets_f4 = sv.Detections(xyxy=np.array(
            [[1, 1, 1, 1]]), tracker_id=np.array([10]))  # Track 20 disappeared
        dets_f4.data = {'face_id': [FACE_ID_UNAUTHORIZED], 'zone_names': [[]]}
        print("\nFrame 4: Track 10 (Unauthorized) exits Restricted, Track 20 disappears")
        events_f4 = event_processor.process_detections(dets_f4)
        print("Generated Events/Alerts:", json.dumps(events_f4, indent=2))

    except Exception as e:
        import traceback
        print(f"An unexpected error occurred: {e}")
        traceback.print_exc()
    finally:
        print("\n--- Event Processor Example Finished ---")
        # Clean up dummy config file
        if os.path.exists(DUMMY_ALERT_CONFIG_PATH):
            try:
                os.remove(DUMMY_ALERT_CONFIG_PATH)
                print(f"Cleaned up dummy config: {DUMMY_ALERT_CONFIG_PATH}")
            except Exception as e:
                print(f"Error cleaning dummy config: {e}")
