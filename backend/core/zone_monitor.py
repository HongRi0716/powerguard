# Zone monitoring and violation detection module

import logging
import numpy as np
import supervision as sv
import yaml
import os  # Add os import for path operations if needed
from typing import Dict, List, Optional, Set, Any

logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s - %(levelname)s - %(message)s')


class ZoneMonitor:
    """Loads zone definitions and monitors detections entering/leaving zones."""

    def __init__(self, zone_config_path: str, video_resolution_wh: tuple = (1920, 1080)):
        """
        Initializes the Zone Monitor by loading zone definitions.

        Args:
            zone_config_path (str): Path to the YAML file containing zone definitions.
                                    Expected format:
                                    ```yaml
                                    zones:
                                      - name: "Restricted Area 1" # Unique identifier
                                        polygon: [[x1, y1], [x2, y2], [x3, y3], ...]
                                        type: "restricted" # Optional type for rules
                                        # Add other metadata as needed
                                      - name: "Safe Zone"
                                        polygon: [...] 
                                        type: "safe"
                                    ```
            video_resolution_wh (tuple): Video resolution (width, height) for scaling zone coordinates.
                                       Default is (1920, 1080).
        """
        logging.info(
            f"ZoneMonitor.__init__ starting with config path: {zone_config_path}")
        logging.info(f"ZoneMonitor video resolution: {video_resolution_wh}")

        # 验证输入参数
        self.zones = {}  # 确保即使初始化失败，此属性也存在
        self.zone_types = {}
        self.zone_authorization = {}
        self.zone_auth_required = {}
        self.video_resolution_wh = video_resolution_wh
        self.zone_config_path = zone_config_path

        if not zone_config_path:
            logging.error("Zone config path is empty or None")
            logging.warning(
                "Zone config path is empty, creating an empty ZoneMonitor")
            return

        if not os.path.exists(zone_config_path):
            logging.error(
                f"Zone config file does not exist at path: {zone_config_path}")
            logging.info(f"Current working directory: {os.getcwd()}")
            absolute_path = os.path.abspath(zone_config_path)
            logging.info(f"Absolute path: {absolute_path}")
            # 尝试创建一个空的配置文件
            try:
                os.makedirs(os.path.dirname(zone_config_path), exist_ok=True)
                with open(zone_config_path, 'w', encoding='utf-8') as f:
                    f.write("zones: []\n")
                logging.info(
                    f"Created empty zone config at {zone_config_path}")
            except Exception as e:
                logging.error(f"Failed to create empty zone config: {e}")
                logging.warning(
                    "Creating an empty ZoneMonitor without loading zones")
                return

        if not os.path.isfile(zone_config_path):
            logging.error(
                f"Zone config path exists but is not a file: {zone_config_path}")
            logging.warning(
                "Zone config path is not a file, creating an empty ZoneMonitor")
            return

        # 验证视频分辨率
        if not isinstance(video_resolution_wh, tuple) or len(video_resolution_wh) != 2:
            logging.error(
                f"Invalid video resolution format: {video_resolution_wh}")
            video_resolution_wh = (1920, 1080)  # 使用默认值
            logging.info(
                f"Using default video resolution: {video_resolution_wh}")

        try:
            logging.info("Starting zone loading...")
            self._load_zones()
            logging.info(
                f"Zone loading completed. Loaded {len(self.zones)} zones.")
        except Exception as e:
            logging.exception(f"Error during zone loading: {e}")
            # 捕获异常但不传播，确保ZoneMonitor仍然可用
            logging.warning(
                "Zone loading failed, but ZoneMonitor will be available with empty zones")

    def _load_zones(self):
        """Loads zone polygons from the specified YAML configuration file."""
        logging.info(f"Loading zones from: {self.zone_config_path}")
        try:
            with open(self.zone_config_path, 'r', encoding='utf-8') as f:
                logging.info(f"Zone config file opened successfully")
                file_content = f.read()
                logging.info(f"File content length: {len(file_content)} bytes")
                if len(file_content) < 10:  # 文件内容太短，可能是空文件
                    logging.warning(
                        f"Zone config file seems to be empty or very short: {file_content}")

                try:
                    config_data = yaml.safe_load(file_content)
                    logging.info(
                        f"YAML parsed successfully: {type(config_data)}")
                except yaml.YAMLError as yaml_err:
                    logging.error(f"YAML parsing error: {yaml_err}")
                    raise

            if not config_data:
                logging.warning(
                    f"Zone configuration file '{self.zone_config_path}' is empty (None after YAML parsing)")
                return

            if 'zones' not in config_data:
                logging.warning(
                    f"Zone configuration file '{self.zone_config_path}' is missing 'zones' key. Available keys: {list(config_data.keys())}")
                return

            # Clear existing zones before loading
            self.zones = {}
            self.zone_types = {}
            self.zone_authorization = {}
            self.zone_auth_required = {}

            # Track how many zones were loaded successfully
            successful_zones = 0
            failed_zones = 0

            for zone_idx, zone_data in enumerate(config_data['zones']):
                logging.info(f"Processing zone #{zone_idx+1}: {zone_data}")
                name = zone_data.get('name')
                zone_type = zone_data.get('type', 'default')  # Optional type
                # Load optional authorized persons list (ensure it's a list of strings)
                authorized_ids_raw = zone_data.get('authorized_persons', [])
                # Convert IDs to string and handle potential None
                authorized_ids = {str(id)
                                  for id in authorized_ids_raw if id is not None}
                # Load the authorization required flag (defaults to False if not specified)
                auth_required = zone_data.get('authorization_required', False)

                if not name:
                    logging.warning(
                        f"Skipping invalid zone entry in config (missing name): {zone_data}")
                    failed_zones += 1
                    continue

                if name in self.zones:
                    logging.warning(
                        f"Duplicate zone name '{name}' found in config. Overwriting previous definition.")

                try:
                    zone_info = zone_data.copy()
                    polygon_coords = zone_info.pop('polygon', None)
                    if polygon_coords is None:
                        logging.error(
                            f"Missing required 'polygon' key for zone '{name}'")
                        failed_zones += 1
                        continue

                    # Validate polygon coordinates
                    if not isinstance(polygon_coords, list):
                        logging.error(
                            f"Zone '{name}' polygon is not a list: {type(polygon_coords)}")
                        failed_zones += 1
                        continue

                    logging.info(
                        f"Zone '{name}' polygon coordinates: {polygon_coords}")

                    if len(polygon_coords) < 3:
                        logging.error(
                            f"Zone '{name}' has fewer than 3 vertices ({len(polygon_coords)}), which is not a valid polygon.")
                        failed_zones += 1
                        continue

                    try:
                        # 检查每个坐标是否是有效的[x,y]对
                        for i, coord in enumerate(polygon_coords):
                            if not isinstance(coord, list) or len(coord) != 2:
                                logging.error(
                                    f"Invalid coordinate format at index {i}: {coord}")
                                raise ValueError(
                                    f"Invalid coordinate format: expected [x,y], got {coord}")
                            try:
                                x, y = coord
                                # 确保坐标可以转换为整数
                                int(x), int(y)
                            except (ValueError, TypeError) as e:
                                logging.error(
                                    f"Invalid coordinate values at index {i}: {coord}, error: {e}")
                                raise ValueError(
                                    f"Invalid coordinate values: {coord}")
                    except Exception as coord_err:
                        logging.error(
                            f"Error validating polygon coordinates: {coord_err}")
                        failed_zones += 1
                        continue

                    polygon = np.array(polygon_coords, dtype=np.int32)
                    logging.info(
                        f"Successfully converted polygon to numpy array with shape {polygon.shape}")

                    # Explicitly pass only known/expected arguments to sv.PolygonZone
                    known_args = {}

                    try:
                        # 检查supervision版本并使用正确的参数
                        sv_version = getattr(sv, '__version__', '0.0.0')
                        logging.info(f"Supervision版本: {sv_version}")

                        # 在0.25.1版本中，PolygonZone只接受polygon和triggering_anchors参数
                        if sv_version == '0.25.1':
                            # 不使用视频分辨率参数，只传递多边形
                            zone = sv.PolygonZone(polygon=polygon)
                            logging.info("创建PolygonZone成功 (仅使用polygon参数)")
                        else:
                            # 尝试使用不同的参数名称
                            try:
                                zone = sv.PolygonZone(polygon=polygon,
                                                      resolution_wh=self.video_resolution_wh)
                                logging.info(
                                    "使用resolution_wh参数创建PolygonZone成功")
                            except Exception:
                                try:
                                    zone = sv.PolygonZone(polygon=polygon,
                                                          frame_resolution_wh=self.video_resolution_wh)
                                    logging.info(
                                        "使用frame_resolution_wh参数创建PolygonZone成功")
                                except Exception:
                                    # 最后的尝试，只使用多边形参数
                                    zone = sv.PolygonZone(polygon=polygon)
                                    logging.info(
                                        "回退方案：仅使用polygon参数创建PolygonZone成功")

                        logging.info(
                            f"Successfully created PolygonZone for '{name}'")
                    except Exception as zone_err:
                        logging.error(
                            f"Error creating PolygonZone object: {zone_err}")
                        logging.error(f"无法为区域 '{name}' 创建PolygonZone")
                        failed_zones += 1
                        continue

                    # Store the created zone instance
                    self.zones[name] = zone
                    self.zone_types[name] = zone_type
                    # Store authorization
                    self.zone_authorization[name] = authorized_ids
                    self.zone_auth_required[name] = auth_required
                    successful_zones += 1

                    logging.info(
                        f"Loaded zone: '{name}' (Type: {zone_type}, AuthRequired: {auth_required}, "
                        f"AuthorizedIDs: {len(authorized_ids)}) with {len(polygon)} vertices.")
                except KeyError as e:
                    logging.error(
                        f"Error creating PolygonZone for '{name}': {e}")
                    failed_zones += 1
                except Exception as e:
                    logging.error(
                        f"Error creating PolygonZone for '{name}': {e}")
                    logging.exception("详细异常信息")
                    failed_zones += 1

            logging.info(
                f"Zone loading complete: {successful_zones} successful, {failed_zones} failed.")
            if successful_zones == 0 and failed_zones > 0:
                logging.warning(
                    "No zones were loaded successfully. Check zone configuration format.")

        except FileNotFoundError:
            logging.error(
                f"Zone configuration file not found: {self.zone_config_path}")
            raise
        except yaml.YAMLError as e:
            logging.error(
                f"Error parsing zone configuration file '{self.zone_config_path}': {e}")
            raise
        except Exception as e:
            logging.exception(f"Unexpected error loading zones: {e}")
            raise

    def process_detections(self, detections: sv.Detections) -> sv.Detections:
        """
        Triggers all defined zones based on the provided detections and updates 
        detection data with zone information.

        Args:
            detections (sv.Detections): Detections object, expected to have tracker_id 
                                        and potentially face_id from previous steps.

        Returns:
            sv.Detections: The input detections object updated with zone information 
                           in `.data['zone_names']` (list of names of zones the detection is in).
        """
        logging.debug(
            f"Processing {len(detections)} detections against {len(self.zones)} zones")

        if len(detections) == 0 or not self.zones:
            # Ensure data attribute exists even if no processing happens
            if not hasattr(detections, 'data') or detections.data is None:
                detections.data = {}
            detections.data['zone_names'] = [[]
                                             for _ in range(len(detections))]
            detections.data['zone_authorization'] = [{}
                                                     for _ in range(len(detections))]
            logging.debug("No detections or zones to process")
            return detections

        # Initialize zone data for all detections in this frame
        if not hasattr(detections, 'data') or detections.data is None:
            detections.data = {}
        # Initialize lists to store results
        zone_results_for_detections = [[] for _ in range(len(detections))]
        # Dict per detection: {zone_name: is_authorized}
        auth_results_for_detections = [{} for _ in range(len(detections))]

        # Ensure face_id exists in detections.data, default to None if not present
        face_ids = detections.data.get('face_id', [None] * len(detections)) if hasattr(
            detections, 'data') and detections.data is not None else [None] * len(detections)

        for zone_name, zone_instance in self.zones.items():
            try:
                # Check if PolygonZone.trigger method signature in supervision 0.25.1 includes 'detections' parameter
                import inspect
                trigger_signature = inspect.signature(zone_instance.trigger)

                # In some versions trigger may expect a mask instead of detections object
                if 'detections' in trigger_signature.parameters:
                    # Modern API: pass detections object
                    logging.debug(
                        f"Using modern API for zone '{zone_name}': trigger(detections)")
                    mask_in_zone = zone_instance.trigger(detections=detections)
                else:
                    # Legacy API: pass xyxy array (0.25.1 version)
                    logging.debug(
                        f"Using legacy API for zone '{zone_name}': trigger(xyxy)")
                    mask_in_zone = zone_instance.trigger(xyxy=detections.xyxy)

                zone_requires_auth = self.zone_auth_required.get(
                    zone_name, False)
                authorized_set = self.zone_authorization.get(zone_name, set())

                logging.debug(
                    f"Zone '{zone_name}' requires auth: {zone_requires_auth}, authorized set: {authorized_set}")

                # Update the data for detections inside this zone
                for i, is_inside in enumerate(mask_in_zone):
                    if is_inside:
                        zone_results_for_detections[i].append(zone_name)

                        # Check authorization status
                        current_face_id = str(
                            face_ids[i]) if face_ids[i] is not None else None
                        is_authorized = False  # Default to not authorized
                        if zone_requires_auth:
                            if current_face_id and current_face_id in authorized_set:
                                is_authorized = True
                            # else: is_authorized remains False (unidentified or not in list)
                        else:
                            # If zone doesn't require auth, consider everyone authorized for simplicity of status
                            is_authorized = True

                        auth_results_for_detections[i][zone_name] = is_authorized
                        logging.debug(
                            f"Detection #{i} (face_id={current_face_id}) is in zone '{zone_name}', authorized: {is_authorized}")

            except Exception as e:
                logging.exception(f"Error triggering zone '{zone_name}': {e}")
                # Continue with other zones if one fails

        detections.data['zone_names'] = zone_results_for_detections
        # Store dict {zone_name: is_authorized} per detection
        detections.data['zone_authorization'] = auth_results_for_detections
        logging.debug(
            f"Zone processing complete for {len(detections)} detections")
        return detections

    def get_zone_polygons(self) -> Dict[str, np.ndarray]:
        """Returns a dictionary mapping zone names to their polygon coordinates."""
        return {name: zone.polygon for name, zone in self.zones.items()}

    def get_zone_types(self) -> Dict[str, str]:
        """Returns a dictionary mapping zone names to their types."""
        return self.zone_types

    def get_zones(self) -> List[Dict[str, Any]]:
        """Returns the current zones as a list of dictionaries (compatible with saving)."""
        zone_list = []
        for name, zone_instance in self.zones.items():
            zone_data = {
                'name': name,
                'polygon': zone_instance.polygon.tolist(),  # Convert numpy array to list
                'type': self.zone_types.get(name, 'default'),
                # Add auth required flag
                'authorization_required': self.zone_auth_required.get(name, False),
                # Use 'authorized_persons' to match loading code
                'authorized_persons': list(self.zone_authorization.get(name, set()))
            }
            zone_list.append(zone_data)
        return zone_list

    def is_authorized(self, zone_name: str, face_id: str) -> bool:
        """
        Checks if a given face_id is specifically authorized for the given zone.

        Args:
            zone_name (str): The name of the zone.
            face_id (str): The face ID to check.

        Returns:
            bool: True if the face_id is in the authorized list for the zone,
                  False otherwise (including if the zone has no specific list).
        """
        # Safety checks
        if not zone_name or not face_id:
            return False

        if zone_name not in self.zone_authorization:
            return False  # Zone itself unknown or has no auth list defined

        # Check if authorization is required for this zone
        if not self.zone_auth_required.get(zone_name, False):
            return True  # Authorization not required, so everyone is authorized

        # Convert face_id to string to ensure consistent comparison
        face_id_str = str(face_id)
        return face_id_str in self.zone_authorization.get(zone_name, set())

    def save_zones(self, zones_to_save: List[Dict[str, Any]]) -> bool:
        """Saves the provided list of zone dictionaries to the configuration file.

        Args:
            zones_to_save: A list of dictionaries, where each dictionary represents a 
                           zone ('name', 'polygon', 'type', 'authorization_required', 'authorized_ids').

        Returns:
            bool: True if saving was successful, False otherwise.
        """
        logging.info(
            f"Attempting to save {len(zones_to_save)} zones to {self.zone_config_path}")
        # Structure the data as expected by the YAML file
        yaml_data = {'zones': zones_to_save}

        try:
            # Ensure the directory exists (optional, but good practice)
            config_dir = os.path.dirname(self.zone_config_path)
            if config_dir:  # Check if path includes a directory
                os.makedirs(config_dir, exist_ok=True)

            # Write the YAML data
            with open(self.zone_config_path, 'w') as f:
                # Use sort_keys=False to maintain order from the dialog if needed
                yaml.dump(yaml_data, f, default_flow_style=None,
                          sort_keys=False)
            logging.info(
                f"Successfully saved zones to {self.zone_config_path}")
            return True
        except yaml.YAMLError as e:
            logging.error(f"Error formatting data for YAML saving: {e}")
            return False
        except IOError as e:
            logging.error(
                f"Error writing zone configuration file {self.zone_config_path}: {e}")
            return False
        except Exception as e:
            logging.exception(f"Unexpected error saving zones: {e}")
            return False

    def reload_zones(self):
        """Clears existing zones and reloads them from the configuration file."""
        logging.info("Reloading zone definitions...")
        self.zones.clear()
        self.zone_types.clear()
        self.zone_authorization.clear()
        self.zone_auth_required.clear()  # Clear the new dictionary too
        self._load_zones()  # Call the internal loading method again
        logging.info(
            f"Zones reloaded. Current zones: {list(self.zones.keys())}")


# Example Usage
if __name__ == '__main__':
    import os
    import cv2

    # --- Create Dummy Zone Config ---
    DUMMY_CONFIG_PATH = "./temp_zone_config.yaml"
    dummy_config_content = """
    zones:
      - name: "Center Square"
        type: "interaction"
        polygon:
          - [100, 100]
          - [300, 100]
          - [300, 300]
          - [100, 300]
        authorized_persons: ["Admin1", "OperatorA"]
        authorization_required: true
      - name: "Top Left Corner"
        type: "alert"
        polygon: [[0, 0], [150, 0], [150, 150], [0, 150]]
        authorization_required: false
      - name: "Invalid Zone"
        # Missing polygon
    """
    try:
        with open(DUMMY_CONFIG_PATH, 'w') as f:
            f.write(dummy_config_content)
        print(f"Created dummy zone config: {DUMMY_CONFIG_PATH}")

        # --- Initialize ZoneMonitor ---
        zone_monitor = ZoneMonitor(zone_config_path=DUMMY_CONFIG_PATH)
        print(
            f"Initialized ZoneMonitor. Loaded zones: {list(zone_monitor.zones.keys())}")
        zone_polygons = zone_monitor.get_zone_polygons()

        # --- Create Dummy Detections ---
        # Detection 1: Inside Center Square
        det1_xyxy = np.array([[150, 150, 250, 250]])
        # Detection 2: Inside Top Left Corner
        det2_xyxy = np.array([[10, 10, 50, 50]])
        # Detection 3: Outside all defined zones
        det3_xyxy = np.array([[350, 350, 400, 400]])
        # Detection 4: Overlapping both zones
        det4_xyxy = np.array([[80, 80, 180, 180]])

        all_xyxy = np.vstack([det1_xyxy, det2_xyxy, det3_xyxy, det4_xyxy])
        detections = sv.Detections(xyxy=all_xyxy)
        # Add dummy tracker IDs for context
        detections.tracker_id = np.array([1, 2, 3, 4])
        print(f"\nCreated {len(detections)} dummy detections.")

        # --- Process Detections ---
        print("Processing detections through ZoneMonitor...")
        detections_with_zones = zone_monitor.process_detections(detections)

        # --- Check Results ---
        print("\n--- Results ---")
        if hasattr(detections_with_zones, 'data') and 'zone_names' in detections_with_zones.data:
            for i in range(len(detections_with_zones)):
                # Add dummy face_id for auth check example
                face_id_example = ["Unknown", "Admin1",
                                   "PersonX", "OperatorA"][i]
                print(
                    f"Detection {i+1} (TrackID: {detections_with_zones.tracker_id[i]}, Box: {detections_with_zones.xyxy[i]}):")
                print(
                    f"  Zones: {detections_with_zones.data['zone_names'][i]}")
                # Check authorization for each zone the detection is in
                for zone_name in detections_with_zones.data['zone_names'][i]:
                    auth_status = detections_with_zones.data['zone_authorization'][i].get(
                        zone_name, False)
                    print(
                        f"    - Authorized for '{zone_name}' (Face: {face_id_example}): {auth_status}")
        else:
            print("Zone information not found in detections data.")

        # --- Visualize (Optional) ---
        print("\nVisualizing zones and detections...")
        frame_h, frame_w = 400, 400  # Example frame size
        frame = np.zeros((frame_h, frame_w, 3), dtype=np.uint8)

        # Annotators
        box_annotator = sv.BoxAnnotator(
            thickness=1, text_thickness=1, text_scale=0.4)
        # Create PolygonZoneAnnotator for each zone to customize color/thickness
        zone_annotators = {}
        colors = sv.ColorPalette.default()
        for i, (name, zone) in enumerate(zone_monitor.zones.items()):
            zone_annotators[name] = sv.PolygonZoneAnnotator(
                zone=zone,
                color=colors.by_idx(i),
                thickness=1,
                text_thickness=1,
                text_scale=0.4
            )

        # Annotate frame with zones
        for name, annotator in zone_annotators.items():
            frame = annotator.annotate(frame, label=name)

        # Annotate frame with detections and their zones
        labels = []
        for i in range(len(detections_with_zones)):
            zone_str = ", ".join(detections_with_zones.data['zone_names'][i])
            if not zone_str:
                zone_str = "Outside"
            labels.append(
                f"ID:{detections_with_zones.tracker_id[i]} Zones:[{zone_str}]")

        frame = box_annotator.annotate(
            frame, detections=detections_with_zones, labels=labels)

        cv2.imshow("Zone Monitor Test", frame)
        print("Displaying visualization. Press any key to exit.")
        cv2.waitKey(0)
        cv2.destroyAllWindows()

        # --- Test Zone Loading ---
        print("\n--- Test Zone Loading ---")
        print(f"Loaded {len(zone_monitor.zones)} zones:")
        for name, zone in zone_monitor.zones.items():
            print(f" - {name} (Type: {zone_monitor.zone_types.get(name)}, \
                    AuthRequired: {zone_monitor.zone_auth_required.get(name)}, \
                    Authorized: {zone_monitor.zone_authorization.get(name)})")
            print(f"   Polygon: {zone.polygon.tolist()}")

        # --- Test Detection Processing ---
        # Create dummy detections (xyxy, tracker_id, face_id)
        detections = sv.Detections(
            xyxy=np.array([
                [50, 50, 80, 80],     # Inside Top Left
                [150, 150, 180, 180],  # Inside Center Square
                [200, 200, 220, 220],  # Inside Center Square
                [400, 400, 420, 420]  # Outside all zones
            ]),
            tracker_id=np.array([1, 2, 3, 4])
        )
        # Add dummy face_id data
        detections.data = {
            # Corresponding face IDs
            'face_id': ["Visitor1", "Admin1", "Unknown", "OperatorB"]
        }

        print("\n--- Processing Detections ---")
        updated_detections = zone_monitor.process_detections(detections)

        print("\n--- Results ---")
        for i in range(len(updated_detections)):
            tracker_id = updated_detections.tracker_id[i]
            face_id = updated_detections.data.get('face_id', [])[i]
            zones = updated_detections.data.get('zone_names', [])[i]
            auth_status = updated_detections.data.get(
                'zone_authorization', [])[i]
            print(f"Detection (TrackerID: {tracker_id}, FaceID: {face_id})")
            print(f"  In Zones: {zones}")
            print(f"  Authorization Status: {auth_status}")
            # Example check:
            if "Center Square" in auth_status:
                print(
                    f"    -> Authorized for Center Square: {auth_status['Center Square']}")
            if "Top Left Corner" in auth_status:
                print(
                    f"    -> Authorized for Top Left Corner: {auth_status['Top Left Corner']}")

        # --- Test Saving Modified Zones ---
        # Simulate getting zones from UI, modify one
        current_zones_list = zone_monitor.get_zones()
        if current_zones_list:
            current_zones_list[0]['authorized_persons'].append(
                "OperatorB")  # Authorize OperatorB for Center Square
            print("\n--- Saving Modified Zones ---")
            success = zone_monitor.save_zones(current_zones_list)
            if success:
                print("Zones saved successfully.")
                # Verify by reloading
                zone_monitor.reload_zones()
                print("\n--- Zones After Reload ---")
                reloaded_zones = zone_monitor.get_zones()
                for z in reloaded_zones:
                    print(
                        f" - {z['name']}: Authorized={z['authorized_persons']}")
            else:
                print("Failed to save zones.")

    except Exception as e:
        import traceback
        print(f"An unexpected error occurred: {e}")
        traceback.print_exc()
    finally:
        print("\n--- Zone Monitor Example Finished ---")
        # Clean up dummy config file
        if os.path.exists(DUMMY_CONFIG_PATH):
            try:
                os.remove(DUMMY_CONFIG_PATH)
                print(f"Cleaned up dummy config: {DUMMY_CONFIG_PATH}")
            except Exception as e:
                print(f"Error cleaning dummy config: {e}")
