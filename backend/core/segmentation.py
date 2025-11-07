# Segmentation module (integrating SAM and GroundingDINO)

import numpy as np
import cv2
import logging
import supervision as sv  # Use supervision for data structures like Detections
import torch
import os

# Import Model Wrappers
from models.segmentation.sam.sam_model import SamModelWrapper
from models.detection.groundingdino_model import GroundingDINOModel, GROUNDINGDINO_AVAILABLE

# Direct import needed for GroundingDINO prediction function if available
if GROUNDINGDINO_AVAILABLE:
    try:
        from groundingdino.util.inference import predict as gdino_predict
    except ImportError:
        # This case should ideally be covered by GROUNDINGDINO_AVAILABLE, but handle defensively
        logging.error(
            "Could not import groundingdino.util.inference.predict even though library seemed available.")
        GROUNDINGDINO_AVAILABLE = False  # Correct the flag

# Quantization imports (only needed if loading quantized model)
# import torch.quantization # Keep commented unless quantization is enabled/used

logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s - %(levelname)s - %(message)s')


class SegmentationModule:
    """Handles different modes of image segmentation using SAM and potentially other models."""

    def __init__(self, sam_config, gdino_config=None):
        """
        Initializes the segmentation module using model wrappers.

        Args:
            sam_config (dict): Configuration dictionary for SAM, including
                               'model_type', 'checkpoint_path', 'device'.
            gdino_config (dict | None): Configuration for GroundingDINO.
        """
        logging.info("Initializing SegmentationModule...")
        # Device determination might be slightly redundant if wrappers handle it, but good for clarity
        self.device = torch.device(sam_config.get('device', 'cuda'))
        if self.device.type == 'cuda' and not torch.cuda.is_available():
            logging.warning("CUDA specified but not available. Using CPU.")
            self.device = torch.device('cpu')

        # --- Initialize SAM via Wrapper ---
        self.sam_wrapper = None
        self.sam_predictor = None
        self.sam_automask_generator = None
        try:
            # Pass relevant parts of sam_config to the wrapper
            self.sam_wrapper = SamModelWrapper(
                model_type=sam_config.get('model_type', 'vit_h'),
                checkpoint_path=sam_config.get('checkpoint_path'),
                device=str(self.device),  # Pass device string
            )
            self.sam_predictor = self.sam_wrapper.get_predictor()
            self.sam_automask_generator = self.sam_wrapper.get_automask_generator()
            if not self.sam_predictor or not self.sam_automask_generator:
                raise RuntimeError(
                    "Failed to get predictor or generator from SamModelWrapper.")
            logging.info(
                "SAM Wrapper, predictor, and generator obtained successfully.")
        except Exception as e:
            logging.exception(
                "Failed to initialize SAM components via SamModelWrapper.")
            # Decide if this is fatal - likely yes for segmentation features
            raise RuntimeError("SAM Initialization Failed") from e

        # --- Initialize GroundingDINO via Wrapper ---
        self.gdino_wrapper = None
        self.gdino_model_instance = None  # Store the raw model instance
        if gdino_config and GROUNDINGDINO_AVAILABLE:
            try:
                logging.info("Initializing GroundingDINO model via wrapper...")
                self.gdino_wrapper = GroundingDINOModel(
                    config_path=gdino_config['config_path'],
                    checkpoint_path=gdino_config['checkpoint_path'],
                    device=str(self.device)  # Pass device as string
                )
                self.gdino_model_instance = self.gdino_wrapper.get_model()
                if self.gdino_model_instance is None:
                    raise RuntimeError(
                        "GroundingDINOModel wrapper failed to provide model instance.")
                logging.info(
                    "GroundingDINO model instance obtained successfully.")
            except KeyError as e:
                logging.error(
                    f"Missing key in gdino_config: {e}. GroundingDINO disabled.")
            except FileNotFoundError as e:
                logging.error(
                    f"GroundingDINO model file not found: {e}. GroundingDINO disabled.")
            except Exception as e:
                logging.exception(
                    "Failed to initialize GroundingDINO model via wrapper. GroundingDINO disabled.")
                self.gdino_wrapper = None
                self.gdino_model_instance = None
        elif gdino_config:
            logging.warning(
                "GroundingDINO config provided, but library components were not found. Text segmentation disabled.")
        else:
            logging.info(
                "GroundingDINO config not provided. Text segmentation disabled.")

        self.current_image = None
        self.image_features_set = False
        # Store gdino_config for later use (e.g., thresholds)
        self.gdino_config = gdino_config

    def set_image(self, image_bgr):
        """
        Sets the current image for segmentation (primarily for SAM predictor).

        Args:
            image_bgr (np.ndarray): The image in BGR format.

        Returns:
            bool: True if image was set successfully, False otherwise.
        """
        if self.sam_predictor is None:
            logging.error("Cannot set image: SAM predictor not initialized.")
            return False

        self.current_image = image_bgr.copy()
        # Set image in the SAM predictor obtained from the wrapper
        try:
            self.sam_predictor.set_image(image_bgr)
            self.image_features_set = True
            logging.debug("Image features set in SAM predictor.")
            return True
        except Exception as e:
            logging.exception("Failed to set image in SAM predictor.")
            self.image_features_set = False
            self.current_image = None
            return False

    def segment_with_points(self, point_coords, point_labels, multimask_output=False):
        """
        Performs segmentation based on point prompts using the SAM predictor.
        (Input/Output description remains the same)
        """
        if not self.image_features_set:
            logging.error(
                "Cannot segment_with_points: Image not set in SAM predictor.")
            return None
        if self.sam_predictor is None:
            logging.error(
                "Cannot segment_with_points: SAM predictor not available.")
            return None

        # Logic using self.sam_predictor remains largely the same
        try:
            masks, scores, _ = self.sam_predictor.predict(
                point_coords=np.array(point_coords),
                point_labels=np.array(point_labels),
                multimask_output=multimask_output
            )
        except Exception as e:
            logging.exception("Error during SAM predictor.predict (points).")
            return None

        if masks is None or scores is None or len(masks) == 0:
            logging.warning(
                "Segmentation with points did not return valid masks.")
            return None

        # Select the best mask (highest score)
        best_idx = np.argmax(scores)
        high_conf_mask = masks[best_idx:best_idx+1]  # Keep shape (1, H, W)
        high_conf_score = scores[best_idx:best_idx+1]

        # Convert mask to sv.Detections using updated API
        # We need xyxy boxes as well, derive them from the mask
        xyxy = sv.mask_to_xyxy(high_conf_mask)
        detections = sv.Detections(mask=high_conf_mask, xyxy=xyxy)
        # Assign the confidence score
        if len(detections) > 0:
            detections.confidence = high_conf_score
            # Add original point prompts to data if needed for tracking init?
            # detections.data['point_coords'] = [point_coords] # Needs careful handling for batching
            # detections.data['point_labels'] = [point_labels]
            return detections
        else:
            logging.warning(
                "Could not convert best mask to sv.Detections object.")
            return None

    def segment_with_box(self, box_xyxy):
        """
        Performs segmentation based on a bounding box prompt.

        Args:
            box_xyxy (np.ndarray | list): Bounding box in XYXY format (1, 4).

        Returns:
            sv.Detections | None: Detected object (mask, bbox, score) or None if failed.
        """
        if not self.image_features_set:
            logging.error(
                "Cannot segment_with_box: Image not set in SAM predictor.")
            return None
        if self.sam_predictor is None:
            logging.error(
                "Cannot segment_with_box: SAM predictor not available.")
            return None

        # SAM predictor expects box in shape (4,)
        box_np = np.array(box_xyxy).reshape(4)

        # Logic using self.sam_predictor remains largely the same
        try:
            masks, scores, _ = self.sam_predictor.predict(
                box=box_np,
                multimask_output=False  # Typically get one mask for a box prompt
            )
        except Exception as e:
            logging.exception("Error during SAM predictor.predict (box).")
            return None

        if masks is None or scores is None or len(masks) == 0:
            logging.warning(
                "Segmentation with box did not return valid masks.")
            return None

        # Convert mask to sv.Detections using updated API
        xyxy = sv.mask_to_xyxy(masks)
        detections = sv.Detections(mask=masks, xyxy=xyxy)
        if len(detections) > 0:
            detections.confidence = scores
            # Add original box prompt to data if needed?
            # detections.data['prompt_box'] = [box_xyxy]
            return detections
        else:
            logging.warning(
                "Could not convert box mask to sv.Detections object.")
            return None

    def segment_with_text(self, text_prompt):
        """
        Performs segmentation based on a text prompt (Requires GroundingDINO).

        Args:
            text_prompt (str): The text description of the object to segment.

        Returns:
            sv.Detections | None: Detections corresponding to the text prompt.
        """
        # Check if GDINO model instance is available (obtained from wrapper)
        if self.gdino_model_instance is None:
            logging.error(
                "Cannot segment_with_text: GroundingDINO model instance not available.")
            return None
        if self.current_image is None:
            # GDino doesn't strictly need set_image like SAM, but we need the image itself
            logging.error("Cannot segment_with_text: Current image is None.")
            return None
        if not text_prompt or not text_prompt.strip():
            logging.warning("Text prompt is empty. Cannot segment.")
            return sv.Detections.empty()

        # Ensure the predict function is available (checked during init)
        if not GROUNDINGDINO_AVAILABLE:
            logging.error(
                "GroundingDINO library/predict function not available.")
            return None

        logging.info(
            f"Performing text-based detection with prompt: '{text_prompt}'")

        # --- Prediction Logic (moved here from gdino_model.py) ---
        try:
            # 1. Preprocess Image (RGB, Tensor)
            # Use self.current_image which is BGR
            image_rgb = cv2.cvtColor(self.current_image, cv2.COLOR_BGR2RGB)
            # GroundingDINO expects a single tensor (C, H, W)
            image_tensor_chw = torch.from_numpy(image_rgb).permute(
                2, 0, 1).float().to(self.device)

            # 2. Call library predict function using the stored model instance
            # Retrieve thresholds from gdino_config if available, else use defaults
            box_threshold = self.gdino_config.get('box_threshold', 0.35)
            text_threshold = self.gdino_config.get('text_threshold', 0.25)

            boxes, logits, phrases = gdino_predict(
                model=self.gdino_model_instance,
                # GroundingDINO expects a single tensor (C, H, W)
                # Pass the single (C, H, W) tensor directly
                image=image_tensor_chw,
                caption=text_prompt,
                box_threshold=box_threshold,
                text_threshold=text_threshold,
                device=self.device  # Pass the device used by the module
            )

            # 3. Postprocess to sv.Detections
            if boxes is None or logits is None or len(boxes) == 0:
                logging.info(
                    f"GroundingDINO found no objects for prompt '{text_prompt}'")
                return sv.Detections.empty()
            else:
                xyxy = boxes.cpu().numpy()
                confidence = logits.cpu().numpy()
                # GDino is class-agnostic
                class_id = np.zeros(len(xyxy), dtype=int)
                detections = sv.Detections(
                    xyxy=xyxy, confidence=confidence, class_id=class_id)
                detections.data['text_prompt'] = phrases
                detections.data['box_threshold'] = [
                    box_threshold] * len(detections)
                detections.data['text_threshold'] = [
                    text_threshold] * len(detections)
                detections.data['prompt_type'] = ['text'] * len(detections)
                logging.info(
                    f"Found {len(detections)} detections for prompt '{text_prompt}'")
                return detections

        except Exception as e:
            logging.exception(f"Error during segment_with_text: {e}")
            return None

    def segment_automatically(self, filter_classes=None, **automask_args):
        """
        Performs automatic segmentation of all objects in the image using SAM.
        (Input/Output description remains the same)
        """
        # Use the generator obtained from the wrapper
        if self.sam_automask_generator is None:
            logging.error(
                "Cannot segment_automatically: SamAutomaticMaskGenerator not available.")
            return None
        if self.current_image is None:
            logging.error("Cannot segment_automatically: Image not set.")
            return None

        logging.info("Performing automatic segmentation...")
        # Logic using self.sam_automask_generator remains largely the same
        try:
            # Ensure image is RGB
            image_rgb = cv2.cvtColor(self.current_image, cv2.COLOR_BGR2RGB)
            masks_data = self.sam_automask_generator.generate(image_rgb)
        except Exception as e:
            logging.exception("Error during automatic mask generation.")
            return None

        if not masks_data:
            logging.info("Automatic segmentation returned no masks.")
            return sv.Detections.empty()

        # Convert SAM AutomaticMaskGenerator output to sv.Detections
        # Output format is list[dict], keys: 'segmentation', 'area', 'bbox', 'predicted_iou', 'point_coords', 'stability_score', 'crop_box'
        try:
            # Extract masks
            masks = np.array([d['segmentation']
                             for d in masks_data])  # (N, H, W)
            # Create base detections object using updated API
            xyxy = sv.mask_to_xyxy(masks)
            detections = sv.Detections(mask=masks, xyxy=xyxy)

            # Extract bounding boxes (XYWH format from SAM) and convert to XYXY
            bboxes_xywh = np.array([d['bbox'] for d in masks_data])
            # Use supervision's conversion which is often more robust than just bbox
            detections.xyxy = sv.mask_to_xyxy(masks)
            # Alternatively, convert SAM's bbox: detections.xyxy = sv.box_convert(bboxes_xywh, sv.BoxFormat.XYWH, sv.BoxFormat.XYXY)

            # Add other data
            detections.confidence = np.array(
                [d['predicted_iou'] for d in masks_data])
            detections.area = np.array([d['area'] for d in masks_data])
            # Store other potentially useful info in the .data dict
            detections.data['stability_score'] = np.array(
                [d['stability_score'] for d in masks_data])
            detections.data['point_coords'] = [d['point_coords']
                                               for d in masks_data]
            detections.data['crop_box'] = [d['crop_box'] for d in masks_data]
            detections.data['prompt_type'] = ['auto'] * len(detections)

            logging.info(
                f"Automatic segmentation generated {len(detections)} detections.")

            # Placeholder for filtering logic (e.g., by class if a detector is run)
            if filter_classes:
                logging.warning(
                    "Class filtering in automatic segmentation is not implemented.")

            return detections
        except Exception as e:
            logging.exception(
                f"Error converting automatic masks to sv.Detections: {e}")
            return None

    def reset(self):
        """Resets the image features in the SAM predictor."""
        # Only need to reset the predictor if it exists
        if self.sam_predictor:
            try:
                self.sam_predictor.reset_image()
                logging.info("SAM predictor reset.")
            except Exception as e:
                logging.exception("Error resetting SAM predictor.")
        else:
            logging.warning(
                "Attempted to reset, but SAM predictor is not available.")

        self.current_image = None
        self.image_features_set = False
        # No need to reset the wrappers themselves unless reloading models
        logging.info("SegmentationModule reset (image cleared).")


# Example Usage - Needs significant update to reflect wrapper usage
if __name__ == '__main__':
    import os

    # --- Configuration ---
    # Use the same dummy checkpoint logic as in sam_model.py
    DUMMY_CHECKPOINT_FOR_TESTING = './sam_vit_h_4b8939.pth'  # Adjust name as needed
    MODEL_TYPE_FOR_TESTING = 'vit_h'
    DEVICE = 'cuda' if torch.cuda.is_available() else 'cpu'

    # Create dummy checkpoint if real one missing
    created_dummy_checkpoint = False
    if not os.path.exists(DUMMY_CHECKPOINT_FOR_TESTING):
        print(
            f"Warning: Real checkpoint '{DUMMY_CHECKPOINT_FOR_TESTING}' not found. Creating dummy.")
        try:
            with open(DUMMY_CHECKPOINT_FOR_TESTING, 'w') as f:
                f.write('dummy')
            created_dummy_checkpoint = True
        except Exception as e:
            print(f"Could not create dummy checkpoint: {e}")
            # Exit if cannot proceed
            import sys
            sys.exit(1)

    # Create a dummy image
    dummy_image_path = "./dummy_image_seg_test.png"
    img_height, img_width = 150, 200
    dummy_img = np.zeros((img_height, img_width, 3), dtype=np.uint8)
    box_coords_int = (img_width // 4, img_height // 4, 3 *
                      img_width // 4, 3 * img_height // 4)
    cv2.rectangle(dummy_img, (box_coords_int[0], box_coords_int[1]),
                  (box_coords_int[2], box_coords_int[3]), (255, 255, 255), -1)
    cv2.imwrite(dummy_image_path, dummy_img)
    print(f"Created dummy image: {dummy_image_path}")

    # --- Test ---
    segmentation_module = None
    try:
        print("\n--- Initializing Segmentation Module ---")
        sam_config = {
            'model_type': MODEL_TYPE_FOR_TESTING,
            'checkpoint_path': DUMMY_CHECKPOINT_FOR_TESTING,
            'device': DEVICE
        }
        # --- Dummy GroundingDINO Config (Replace with real paths if testing text) ---
        gdino_config = None
        # gdino_repo_path = "./models/GroundingDINO" # Add if needed
        # if os.path.exists(gdino_repo_path + "/groundingdino/config/GroundingDINO_SwinT_OGC.py"):
        #      gdino_config = {
        #          'config_path': gdino_repo_path + "/groundingdino/config/GroundingDINO_SwinT_OGC.py",
        #          'checkpoint_path': "./models/groundingdino_checkpoints/groundingdino_swint_ogc.pth"
        #      }
        # else:
        #      print("GDino config/checkpoint not found, skipping text segmentation test.")

        # Initialize the module
        segmentation_module = SegmentationModule(
            sam_config=sam_config, gdino_config=gdino_config)

        print("\n--- Loading Image ---")
        image = cv2.imread(dummy_image_path)
        if image is None:
            raise FileNotFoundError(
                f"Failed to load dummy image: {dummy_image_path}")

        if segmentation_module.set_image(image):
            print("Image set successfully.")

            # --- Test Point Segmentation ---
            center_point = [[img_width // 2, img_height // 2]]
            center_label = [1]
            print(f"\n--- Testing Segmentation with Point: {center_point} ---")
            detections_point = segmentation_module.segment_with_points(
                center_point, center_label)
            if detections_point is not None:
                print(
                    f"Point segmentation successful. Detections: {detections_point}")
                print(f"Confidence: {detections_point.confidence}")
                # Visualize
                mask_annotator = sv.MaskAnnotator()
                annotated_frame = mask_annotator.annotate(
                    scene=image.copy(), detections=detections_point)
                cv2.imshow("Point Segmentation Result", annotated_frame)
                cv2.waitKey(1000)  # Display for 1 second
            else:
                print("Point segmentation failed.")

            # --- Test Box Segmentation ---
            box_xyxy = [[box_coords_int[0], box_coords_int[1],
                         box_coords_int[2], box_coords_int[3]]]
            print(f"\n--- Testing Segmentation with Box: {box_xyxy} ---")
            detections_box = segmentation_module.segment_with_box(box_xyxy)
            if detections_box is not None:
                print(
                    f"Box segmentation successful. Detections: {detections_box}")
                print(f"Confidence: {detections_box.confidence}")
                # Visualize
                box_annotator = sv.BoxAnnotator()
                mask_annotator = sv.MaskAnnotator()
                labels = [
                    f"conf: {conf:.2f}" for conf in detections_box.confidence]
                annotated_frame = image.copy()
                annotated_frame = mask_annotator.annotate(
                    scene=annotated_frame, detections=detections_box)
                annotated_frame = box_annotator.annotate(
                    scene=annotated_frame, detections=detections_box, labels=labels)
                cv2.imshow("Box Segmentation Result", annotated_frame)
                cv2.waitKey(1000)  # Display for 1 second
            else:
                print("Box segmentation failed.")

            # --- Test Text Segmentation (Placeholder) ---
            print("\n--- Testing Segmentation with Text --- ")
            detections_text = segmentation_module.segment_with_text(
                "white rectangle")
            if detections_text is not None and len(detections_text) > 0:
                print(
                    f"Text segmentation successful. Detections: {detections_text}")
                # Visualize
                box_annotator = sv.BoxAnnotator()
                labels = [
                    f"{ph} ({conf:.2f})"
                    for ph, conf in zip(detections_text.data['text_prompt'], detections_text.confidence)
                ]
                annotated_frame = box_annotator.annotate(
                    scene=image.copy(), detections=detections_text, labels=labels)
                cv2.imshow(
                    "Text Segmentation Result (GroundingDINO Boxes)", annotated_frame)
                cv2.waitKey(1000)  # Display for 1 second
            elif detections_text is not None:  # Empty detections
                print("Text segmentation ran, but no objects found for the prompt.")
            else:
                print("Text segmentation failed or GroundingDINO not initialized.")

            # --- Test Automatic Segmentation (Placeholder) ---
            print("\n--- Testing Automatic Segmentation (Placeholder) ---")
            detections_auto = segmentation_module.segment_automatically()
            if detections_auto is not None:
                print(
                    f"Automatic segmentation successful (if implemented). Found {len(detections_auto)} objects.")
                # Visualize
                mask_annotator = sv.MaskAnnotator()
                # Sort detections by area for potentially cleaner visualization
                detections_auto = detections_auto[np.argsort(
                    -detections_auto.area)]
                annotated_frame = mask_annotator.annotate(
                    scene=image.copy(), detections=detections_auto)
                cv2.imshow("Automatic Segmentation Result", annotated_frame)
                cv2.waitKey(1000)  # Display for 1 second
            elif detections_auto is not None:
                print("Automatic segmentation ran but found 0 objects.")
            else:
                print("Automatic segmentation failed or not implemented.")

        else:
            print("Failed to set image in segmentation module.")

    except ImportError as e:
        print(
            f"ImportError: {e}. Make sure segment-anything and supervision are installed.")
    except RuntimeError as e:
        print(f"RuntimeError during initialization or processing: {e}")
    except FileNotFoundError as e:
        print(f"FileNotFoundError: {e}")
    except Exception as e:
        import traceback
        print(f"An unexpected error occurred: {e}")
        traceback.print_exc()
    finally:
        print("\n--- Example Usage Finished ---")
        cv2.destroyAllWindows()
        # Clean up dummy files
        if created_dummy_checkpoint and os.path.exists(DUMMY_CHECKPOINT_FOR_TESTING):
            try:
                os.remove(DUMMY_CHECKPOINT_FOR_TESTING)
                print("Cleaned up dummy checkpoint.")
            except Exception as e:
                print(f"Error cleaning dummy checkpoint: {e}")
        if os.path.exists(dummy_image_path):
            try:
                os.remove(dummy_image_path)
                print("Cleaned up dummy image.")
            except Exception as e:
                print(f"Error cleaning dummy image: {e}")
