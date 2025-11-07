# core/module_loader.py

import logging
import os
import yaml
import torch
from typing import Any, Dict, Tuple, Optional
from pathlib import Path
import traceback

# Core module imports
from core.segmentation import SegmentationModule
from core.tracking import TrackingModule
from core.id_association import IdAssociationModule
from core.zone_monitor import ZoneMonitor
from core.event_processor import EventProcessor

# Model imports (assuming these are the correct paths now)
from models.face.face_detector import FaceDetector
from models.face.face_recognizer import FaceRecognizer

# UI imports needed temporarily if we keep checkbox update here
# (better to move this specific update back to MainWindow)
from PySide6.QtWidgets import QCheckBox

# Type hint for args object (can be refined if Args class is defined)
ArgsType = Any

# Define custom exceptions for initialization errors


class InitializationError(Exception):
    # Base class for module initialization errors.
    pass


class ConfigError(InitializationError):
    # Error related to configuration values or files.
    pass


class ModelError(InitializationError):
    # Error related to loading or finding model files.
    pass


def _get_config_value(config_key: str, configs: Dict, args: Optional[ArgsType], arg_name: str | None, default: Any = None) -> Any:
    # Internal helper to get config value with priority: YAML -> Args -> Default.
    # config_key format: \"section.key\" e.g., \"sam.checkpoint_path\"
    try:
        section, key = config_key.split('.', 1)
    except ValueError:
        logging.error(f"Invalid config key format: {config_key}")
        return default

    # 1. Try YAML config
    yaml_value = configs.get(section, {}).get(key)
    if yaml_value is not None:
        logging.debug(f"Using config '{config_key}' from YAML: {yaml_value}")
        return yaml_value

    # 2. Try command-line args
    if arg_name and args and hasattr(args, arg_name):
        arg_value = getattr(args, arg_name, None)
        if arg_value is not None:
            logging.debug(
                f"Using config '{config_key}' from arg '{arg_name}': {arg_value}")
            return arg_value

    # 3. Use default
    logging.debug(f"Using default value for config '{config_key}': {default}")
    return default


def initialize_core_modules(app_configs: Dict, args: Optional[ArgsType]) -> Tuple[Optional[TrackingModule], Optional[IdAssociationModule], Optional[ZoneMonitor], Optional[EventProcessor]]:
    # Initializes Segmentation, Tracking, Face, Zone, Event modules.
    # Args:
    #     app_configs: Dictionary containing loaded configuration sections.
    #     args: Command-line arguments object.
    # Returns:
    #     A tuple containing initialized modules:
    #     (tracking_module, id_associator, zone_monitor, event_processor)
    #     Returns (None, None, None, None) if a critical error prevents initialization.
    # Raises:
    #     ConfigError: If essential configuration is missing or invalid.
    #     ModelError: If essential model files cannot be found or loaded.
    #     ImportError: If a required library is missing.
    logging.info("Initializing core processing modules...")
    tracking_module = None
    id_associator = None
    zone_monitor = None
    event_processor = None

    try:
        # --- Get device first, as many modules need it ---
        device = _get_config_value(
            "sam.device", app_configs, args, "device", "cuda")
        if device == 'cuda' and not torch.cuda.is_available():
            logging.warning(
                "CUDA specified but not available. Falling back to CPU for core modules.")
            device = 'cpu'

        # --- SAM Config ---
        sam_checkpoint = _get_config_value(
            "sam.checkpoint_path", app_configs, args, "sam_checkpoint", './data/checkpoints/sam_vit_h_4b8939.pth'
        )
        sam_model_type = _get_config_value(
            "sam.model_type", app_configs, args, "sam_model_type", "vit_h")

        absolute_sam_checkpoint = os.path.abspath(sam_checkpoint)
        logging.info(
            f"Checking for SAM checkpoint at absolute path: {absolute_sam_checkpoint}")
        if not sam_checkpoint or not os.path.exists(sam_checkpoint):
            # Make SAM essential - raise error if not found
            raise ModelError(
                f"Essential SAM checkpoint not found: {sam_checkpoint}")

        sam_config = {
            'model_type': sam_model_type,
            'checkpoint_path': sam_checkpoint,
            'device': device
        }

        # Initialize tracking_config early with segtracker defaults
        tracking_config = app_configs.get('segtracker', {}).copy()

        # --- GroundingDINO Config --- (Optional for core tracking)
        gdino_config_path = _get_config_value(
            "gdino.config_path", app_configs, args, "gdino_config", None)
        gdino_checkpoint_path = _get_config_value(
            "gdino.checkpoint_path", app_configs, args, "gdino_checkpoint", None)
        gdino_config = None
        if gdino_config_path and gdino_checkpoint_path:
            if os.path.exists(gdino_config_path) and os.path.exists(gdino_checkpoint_path):
                gdino_config = {
                    'config_path': gdino_config_path,
                    'checkpoint_path': gdino_checkpoint_path
                }
                # 从gdino配置中获取box_threshold和text_threshold
                gdino_box_threshold = _get_config_value(
                    "gdino.box_threshold", app_configs, args, None, 0.35)
                gdino_text_threshold = _get_config_value(
                    "gdino.text_threshold", app_configs, args, None, 0.25)
                gdino_config['box_threshold'] = gdino_box_threshold
                gdino_config['text_threshold'] = gdino_text_threshold

                # 获取自动检测相关配置
                auto_add_new_targets = _get_config_value(
                    "gdino.auto_add_new_targets", app_configs, args, None, False)
                auto_detect_prompt = _get_config_value(
                    "gdino.auto_detect_prompt", app_configs, args, None, "person")

                # 将自动检测配置传递给tracking_config
                tracking_config['auto_add_new_targets'] = auto_add_new_targets
                tracking_config['auto_detect_prompt'] = auto_detect_prompt

                logging.info(
                    f"GroundingDINO config found: {gdino_config_path}")
                logging.info(
                    f"Auto detect enabled: {auto_add_new_targets}, prompt: '{auto_detect_prompt}'")
            else:
                logging.warning(
                    f"GroundingDINO config/checkpoint not found. Text tracking will be disabled.")
        else:
            logging.info(
                "GroundingDINO config/checkpoint not provided. Text tracking will be disabled.")

        # Initialize SegmentationModule (Essential)
        try:
            segmentation_module = SegmentationModule(
                sam_config=sam_config, gdino_config=gdino_config)
        except Exception as seg_e:
            raise InitializationError(
                f"Failed to initialize SegmentationModule: {seg_e}") from seg_e

        # --- DeAOT Config & Tracking Module --- (Essential)

        # Consolidate tracking configuration (Initialization moved earlier)
        # Start with defaults that might be in segtracker config
        # tracking_config = app_configs.get('segtracker', {}).copy() # <-- REMOVE THIS LINE
        # Merge/overwrite with specific tracking_module config if it exists
        tracking_config.update(app_configs.get('tracking_module', {}))
        # Merge/overwrite with AOT config (tracker implementation details)
        aot_config = app_configs.get('deaot', {})
        tracking_config.update(aot_config)

        # Validate required AOT keys within the combined config
        required_aot_keys = ['model_path', 'aot_repo_path', 'max_obj_num']
        for key in required_aot_keys:
            if key not in tracking_config or tracking_config[key] is None:
                raise ConfigError(
                    f"Required AOT tracker key '{key}' missing in merged tracking configuration ('deaot', 'segtracker', or 'tracking_module' sections).")

        # Handle GPU ID
        if 'gpu_id' not in tracking_config:
            if device == 'cpu':
                logging.warning(
                    "Device is CPU, but AOTTracker might expect a gpu_id. Setting gpu_id=0.")
                tracking_config['gpu_id'] = 0
            else:
                try:
                    gpu_id = int(device.split(':')[-1])
                    tracking_config['gpu_id'] = gpu_id
                    logging.info(f"Setting AOT tracker GPU ID to: {gpu_id}")
                except (ValueError, IndexError):
                    logging.warning(
                        f"Could not parse GPU ID from device '{device}'. Using default gpu_id=0 for AOT.")
                    tracking_config['gpu_id'] = 0
        else:
            logging.info(
                f"Using gpu_id from loaded config: {tracking_config['gpu_id']}")

        # Apply command-line overrides to the consolidated config
        if hasattr(args, 'no_auto_init_tracking') and args.no_auto_init_tracking:
            tracking_config['auto_add_new_targets'] = False
            logging.info(
                "Overriding auto_add_new_targets to False due to command-line flag.")

        # 记录auto_add_new_targets的最终设置值
        logging.info(
            f"Final auto_add_new_targets setting: {tracking_config.get('auto_add_new_targets', False)}")

        if hasattr(args, 'sam_gap') and args.sam_gap is not None:
            tracking_config['sam_gap'] = args.sam_gap
            logging.info(
                f"Overriding sam_gap to {args.sam_gap} due to command-line flag.")
        if hasattr(args, 'lost_threshold') and args.lost_threshold is not None:
            tracking_config['lost_track_threshold'] = args.lost_threshold
            logging.info(
                f"Overriding lost_track_threshold to {args.lost_threshold} due to command-line flag.")
        # Add override for the new auto_detect_prompt if needed (example)
        # if hasattr(args, 'auto_detect_prompt') and args.auto_detect_prompt:
        #     tracking_config['auto_detect_prompt'] = args.auto_detect_prompt
        #     logging.info(f"Overriding auto_detect_prompt to '{args.auto_detect_prompt}' due to command-line flag.")

        # Initialize the Tracker implementation first
        # This assumes the Tracker class constructor primarily needs the AOT-specific args
        # which are now part of tracking_config
        from models.tracking.tracker import Tracker  # Ensure Tracker is imported
        try:
            # Pass the combined config
            tracker_instance = Tracker(aot_args=tracking_config)
        except Exception as tracker_e:
            raise InitializationError(
                f"Failed to initialize Tracker implementation: {tracker_e}") from tracker_e

        # Now initialize TrackingModule, passing the tracker instance and the consolidated config
        try:
            tracking_module = TrackingModule(
                segmentation_module=segmentation_module,
                tracker_instance=tracker_instance,  # Pass the initialized tracker
                module_config=tracking_config     # Pass the consolidated config
            )
        except Exception as track_e:
            raise InitializationError(
                f"Failed to initialize TrackingModule: {track_e}") from track_e

        # --- Face Modules & ID Association Config --- (Optional for core tracking)
        face_detector = None
        face_recognizer = None
        id_associator = None  # Initialize to None
        try:
            face_rec_model_path = _get_config_value(
                "face.recognizer.model_path", app_configs, args, "face_rec_model", None)
            known_faces_dir_path = _get_config_value(
                "face.recognizer.known_faces_dir", app_configs, args, "known_faces_dir", None)
            face_metadata_path = _get_config_value(
                "face.recognizer.metadata_path", app_configs, args, "face_metadata_file", None)
            face_rec_threshold = _get_config_value(
                "face.recognizer.threshold", app_configs, args, "face_threshold", 0.6)

            # Try system config first for metadata, fallback to face config
            id_assoc_metadata_path = _get_config_value(
                "system.face_metadata_file", app_configs, args, "face_metadata_file", None)
            if id_assoc_metadata_path is None:
                id_assoc_metadata_path = face_metadata_path
                if id_assoc_metadata_path:
                    logging.info(
                        f"Using metadata path from face config: {id_assoc_metadata_path}")
                else:
                    logging.warning(
                        "No face metadata path configured in system or face configs.")
            else:
                logging.info(
                    f"Using metadata path from system config: {id_assoc_metadata_path}")

            # Initialize Face Detector (needed by both recognizer and associator)
            try:
                face_detector = FaceDetector()
            except Exception as det_e:
                logging.error(f"Failed to initialize FaceDetector: {det_e}")
                face_detector = None  # Continue without face features if detector fails

            # Initialize Face Recognizer (only if detector succeeded and config is present)
            if face_detector and face_rec_model_path and known_faces_dir_path:
                try:
                    face_recognizer = FaceRecognizer(
                        model_path=face_rec_model_path,
                        known_faces_dir=known_faces_dir_path,
                        face_detector=face_detector,  # Pass detector here
                        threshold=face_rec_threshold
                    )
                    if not face_recognizer.is_ready():
                        logging.warning(
                            "Face Recognizer initialized but model failed to load. Face recognition disabled.")
                        face_recognizer = None  # Disable if model loading failed
                except Exception as rec_e:
                    logging.error(
                        f"Failed to initialize FaceRecognizer: {rec_e}")
                    face_recognizer = None
            else:
                logging.info(
                    "Face Recognizer configuration missing or detector failed. Face recognition disabled.")

            # Initialize ID Association Module (only if detector and recognizer succeeded and metadata path exists)
            if face_detector and face_recognizer and id_assoc_metadata_path:
                try:
                    id_associator = IdAssociationModule(
                        face_detector=face_detector,
                        face_recognizer=face_recognizer,
                        metadata_path=id_assoc_metadata_path
                    )
                except Exception as assoc_e:
                    logging.error(
                        f"Failed to initialize IdAssociationModule: {assoc_e}")
                    id_associator = None
            else:
                logging.info(
                    "ID Association module disabled due to missing detector, recognizer, or metadata path.")

        except Exception as face_e:
            logging.exception(
                f"Error during face module initialization: {face_e}")
            # Non-critical, allow tracking to proceed without face ID
            id_associator = None

        # --- Zone Monitor & Event Processor Config --- (Optional for core tracking)
        zone_monitor = None
        event_processor = None
        try:
            # Initialize zone monitoring if enabled
            logging.info("Checking if zone monitoring is enabled...")
            zone_enabled = _get_config_value(
                "zone.enabled", app_configs, args, "zone_enabled", True)
            logging.info(f"Zone monitoring enabled: {zone_enabled}")

            if zone_enabled:
                logging.info("Starting zone monitor initialization")
                zone_config_path = _get_config_value(
                    "zone.config_path", app_configs, args, "zone_config", None)
                logging.info(f"Initial zone_config_path: {zone_config_path}")

                # Validate zone configuration path
                if not zone_config_path:
                    logging.warning(
                        "Zone monitoring enabled but no config path specified. Using default path.")
                    zone_config_path = "configs/system_configs/zone_config.yaml"
                    logging.info(
                        f"Using default zone_config_path: {zone_config_path}")

                # Check if path exists, try to handle relative paths
                if not Path(zone_config_path).exists():
                    logging.warning(
                        f"Zone config path does not exist: {zone_config_path}")
                    # Try alternative path resolutions
                    alt_paths = [
                        zone_config_path,  # Original path
                        # Absolute from current dir
                        str(Path(os.getcwd()) / zone_config_path),
                        str(Path(os.path.dirname(os.path.abspath(__file__))
                                 ) / ".." / zone_config_path)  # Relative to module
                    ]

                    logging.info(f"Current working directory: {os.getcwd()}")
                    logging.info(
                        f"Module directory: {os.path.dirname(os.path.abspath(__file__))}")
                    logging.info(f"Trying alternative paths: {alt_paths}")

                    zone_config_found = False
                    for path in alt_paths:
                        logging.info(f"Checking path: {path}")
                        if Path(path).exists():
                            zone_config_path = path
                            logging.info(
                                f"Found zone config at resolved path: {path}")
                            zone_config_found = True
                            break

                    if not zone_config_found:
                        logging.error(
                            f"Zone monitoring enabled but config path not found in any location: {zone_config_path}")
                        logging.error(f"Searched paths: {alt_paths}")
                        # Skip zone monitor initialization without crashing
                        logging.error(
                            "Zone monitor initialization SKIPPED due to missing config file.")
                        # 尝试创建一个空的区域配置文件
                        try:
                            logging.info(
                                "Attempting to create a default zone config file...")
                            os.makedirs(os.path.dirname(
                                zone_config_path), exist_ok=True)
                            with open(zone_config_path, 'w', encoding='utf-8') as f:
                                f.write("zones: []\n")
                            logging.info(
                                f"Created empty zone config at {zone_config_path}")
                            zone_config_found = True
                        except Exception as create_e:
                            logging.error(
                                f"Failed to create default zone config: {create_e}")
                else:
                    logging.info(
                        f"Zone config path exists: {zone_config_path}")
                    zone_config_found = True

                # Only proceed with zone monitor initialization if config is found
                if zone_config_found:
                    # Get video resolution from config or use default
                    video_width = _get_config_value(
                        "input.video_width", app_configs, args, "video_width", 1920)
                    video_height = _get_config_value(
                        "input.video_height", app_configs, args, "video_height", 1080)
                    video_resolution = (video_width, video_height)
                    logging.info(f"Using video resolution: {video_resolution}")

                    try:
                        logging.info(
                            f"Attempting to create ZoneMonitor with config path: {zone_config_path} and resolution: {video_resolution}")
                        logging.info(
                            f"Initializing ZoneMonitor with config: {zone_config_path}")
                        zone_monitor = ZoneMonitor(
                            zone_config_path, video_resolution_wh=video_resolution)
                        logging.info(
                            f"Zone monitor initialized with config: {zone_config_path}")

                        # Verify zones were actually loaded
                        if not zone_monitor.zones:
                            logging.warning(
                                "Zone monitor initialized but no zones were loaded. Check zone configuration format.")
                    except Exception as e:
                        logging.error(
                            f"Failed to initialize zone monitor: {str(e)}")
                        logging.error(
                            "Zone monitor initialization stack trace:")
                        logging.error(traceback.format_exc())
                        # Create a fallback empty ZoneMonitor to prevent crashes
                        try:
                            logging.info(
                                "Attempting to create fallback empty ZoneMonitor")
                            # 使用类的__new__创建实例，并手动初始化必要的属性
                            zone_monitor = ZoneMonitor.__new__(ZoneMonitor)
                            # 设置必要的属性
                            zone_monitor.zones = {}
                            zone_monitor.zone_types = {}
                            zone_monitor.zone_authorization = {}
                            zone_monitor.zone_auth_required = {}
                            zone_monitor.video_resolution_wh = video_resolution
                            zone_monitor.zone_config_path = zone_config_path
                            logging.warning(
                                "Created fallback empty ZoneMonitor to prevent crashes.")
                        except Exception as fallback_e:
                            logging.error(
                                f"Could not create fallback ZoneMonitor: {fallback_e}")
                            zone_monitor = None
                else:
                    # 如果找不到配置文件，不创建ZoneMonitor
                    zone_monitor = None
                    logging.warning(
                        "Zone monitoring initialization skipped due to missing config")
            else:
                logging.info("Zone monitoring is disabled in configuration.")
                # 当zone.enabled为false时，不创建ZoneMonitor实例
                zone_monitor = None
                logging.info(
                    "ZoneMonitor will not be created as monitoring is disabled")

            # 修改EventProcessor初始化，确保可以处理zone_monitor为None的情况
            # 获取alert配置路径
            alert_config_path = _get_config_value(
                "alert.config_path", app_configs, args, "alert_config", None)
            logging.info(f"Alert config path: {alert_config_path}")

            if not alert_config_path or not os.path.exists(alert_config_path) or zone_monitor is None:
                if not zone_monitor:
                    logging.info(
                        "Event processing disabled as ZoneMonitor is not available")
                else:
                    logging.warning(
                        f"Alert config file not found: '{alert_config_path}'. Event processing disabled.")
            else:
                try:
                    logging.info("Initializing EventProcessor")
                    event_processor = EventProcessor(
                        alert_config_path=alert_config_path,
                        zone_monitor=zone_monitor
                    )
                    logging.info("Event Processor initialized.")
                except Exception as proc_e:
                    logging.error(
                        f"Failed to initialize Event Processor: {proc_e}")
                    logging.error(
                        "Event Processor initialization stack trace:")
                    logging.error(traceback.format_exc())
                    event_processor = None

        except Exception as zone_alert_e:
            logging.exception(
                f"Error during zone/event module initialization: {zone_alert_e}")
            # Non-critical, allow tracking to proceed
            zone_monitor = None
            event_processor = None

        # 确保当zone.enabled=true但初始化失败时提供适当的反馈
        if zone_enabled and zone_monitor is None:
            logging.warning(
                "ZoneMonitor initialization failed, but system will continue without zone monitoring")

        # --- Final Logging & Return ---
        logging.info("Core processing modules initialization finished.")
        # Note: Cannot update status bar message from here anymore

        # Cannot update control panel checkbox from here directly
        # MainWindow should handle this after calling this function
        # if tracking_module and control_panel:
        #      control_panel.auto_detect_checkbox.setChecked(tracking_module.auto_add_new_targets)

        return tracking_module, id_associator, zone_monitor, event_processor

    except (ConfigError, ModelError, InitializationError, ImportError) as init_e:
        # Log the specific initialization error and raise it for MainWindow to handle
        logging.error(
            f"Core module initialization failed: {init_e}", exc_info=True)
        raise init_e
    except Exception as e:
        # Catch any unexpected errors during initialization
        logging.exception(
            "Critical unexpected error initializing core modules.")
        # Raise a generic InitializationError
        raise InitializationError(
            f"An unexpected error occurred during initialization: {e}") from e
