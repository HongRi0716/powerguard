# GroundingDINO model wrapper

import logging
import os
import sys
import torch
import supervision as sv
import numpy as np
import cv2  # For image preprocessing

# --- GroundingDINO Imports ---
# Attempt imports - user must ensure the library is installed or path is correct
try:
    from groundingdino.models import build_model
    from groundingdino.util.slconfig import SLConfig
    from groundingdino.util.utils import clean_state_dict
    # Use library's predict
    from groundingdino.util.inference import predict as gdino_predict
    # Use library's load_model
    from groundingdino.util.inference import load_model as gdino_load_model
    # Preprocessing components (might be needed if not using library's predict directly)
    # import groundingdino.datasets.transforms as T
    # from groundingdino.util.inference import preprocess_caption
    # from groundingdino.util import box_ops
except ImportError as e:
    logging.error(
        f"GroundingDINO library components not found: {e}. Please ensure GroundingDINO is installed correctly.")
    # Set a flag or raise to prevent usage?
    GROUNDINGDINO_AVAILABLE = False
else:
    GROUNDINGDINO_AVAILABLE = True

logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s - %(levelname)s - %(message)s')

# --- Constants (Adjust based on chosen implementation) ---
# Default confidence threshold for detections
BOX_THRESHOLD = 0.35
TEXT_THRESHOLD = 0.25  # Often requires a separate text confidence threshold


class GroundingDINOModel:
    """Wrapper for loading and running the GroundingDINO model."""

    def __init__(
        self,
        config_path: str,
        checkpoint_path: str,
        device: str = 'cuda',
        box_threshold: float = BOX_THRESHOLD,
        text_threshold: float = TEXT_THRESHOLD,
    ):
        """
        Initializes and loads the GroundingDINO model.

        Args:
            config_path (str): Path to the GroundingDINO model config file (e.g., *.py).
            checkpoint_path (str): Path to the GroundingDINO model checkpoint file (.pth).
            device (str): Device to load the model onto ('cuda' or 'cpu').
            box_threshold (float): Default bounding box confidence threshold.
            text_threshold (float): Default text confidence threshold.
        """
        if not GROUNDINGDINO_AVAILABLE:
            raise ImportError(
                "GroundingDINO library not loaded. Cannot initialize model.")

        self.config_path = config_path
        self.checkpoint_path = checkpoint_path
        self.device = torch.device(device)
        self.model = None
        self.box_threshold = float(
            box_threshold if box_threshold is not None else BOX_THRESHOLD
        )
        self.text_threshold = float(
            text_threshold if text_threshold is not None else TEXT_THRESHOLD
        )
        # Add processor if needed (e.g., Hugging Face implementation)
        # self.processor = None

        if not os.path.exists(config_path):
            raise FileNotFoundError(
                f"GroundingDINO config not found: {config_path}")
        if not os.path.exists(checkpoint_path):
            raise FileNotFoundError(
                f"GroundingDINO checkpoint not found: {checkpoint_path}")

        self.model = self._load_model()

    def _load_model(self):
        """Loads the model using the GroundingDINO library utilities."""
        logging.info(
            f"Loading GroundingDINO model from: {self.checkpoint_path}")
        logging.info(f"Using GroundingDINO config: {self.config_path}")

        try:
            # Use the utility function from the library
            self.model = gdino_load_model(
                self.config_path, self.checkpoint_path, device=self.device)
            self.model.eval()  # Ensure it's in eval mode
            logging.info(
                f"GroundingDINO model loaded successfully onto {self.device}.")
            return self.model

        except Exception as e:
            logging.exception(
                f"Error loading GroundingDINO model using library function: {e}")
            self.model = None
            raise

    def get_model(self):
        """Returns the loaded GroundingDINO model object."""
        return self.model


# Example Usage (requires model files and actual loading/predict logic)
if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    print("Testing GroundingDINO Wrapper (Actual Logic)...")

    # --- Configuration ---
    # ** IMPORTANT: Replace these with paths to your actual downloaded files **
    # Example paths assumes files are downloaded to models/groundingdino_checkpoints/
    # Path to the cloned repo (if needed for sys.path)
    GDINO_REPO_PATH = "./models/GroundingDINO"
    CONFIG_PATH = os.path.join(
        GDINO_REPO_PATH, "groundingdino/config/GroundingDINO_SwinT_OGC.py")
    CHECKPOINT_PATH = "./models/groundingdino_checkpoints/groundingdino_swint_ogc.pth"
    DEVICE = 'cuda' if torch.cuda.is_available() else 'cpu'

    # Optional: Add repo to path if not installed as package
    # if GDINO_REPO_PATH not in sys.path:
    #     logging.info(f"Adding GroundingDINO repo to sys.path: {GDINO_REPO_PATH}")
    #     sys.path.insert(0, GDINO_REPO_PATH)

    # Re-check availability after potential path modification
    if not GROUNDINGDINO_AVAILABLE:
        try:
            from groundingdino.models import build_model  # Try importing again
            GROUNDINGDINO_AVAILABLE = True
        except ImportError:
            print("GroundingDINO library still not found after potential path add. Please install or check GDINO_REPO_PATH.")
            sys.exit(1)

    # Check if model files exist
    if not os.path.exists(CONFIG_PATH) or not os.path.exists(CHECKPOINT_PATH):
        print("\n*** WARNING ***")
        print(
            f"GroundingDINO config ({CONFIG_PATH}) or checkpoint ({CHECKPOINT_PATH}) not found.")
        print("Please download the model files and update the paths in this script.")
        print("Skipping live model test.")
        sys.exit(0)

    # --- Create Dummy Image ---
    dummy_image_path = "./dummy_image_gdino_test.png"
    img_height, img_width = 300, 400
    dummy_img = np.zeros((img_height, img_width, 3), dtype=np.uint8)
    cv2.rectangle(dummy_img, (50, 50), (350, 250),
                  (0, 255, 0), -1)  # Large Green rectangle
    cv2.circle(dummy_img, (100, 200), 30, (0, 0, 255), -1)  # Small Red circle
    cv2.imwrite(dummy_image_path, dummy_img)
    print(f"Created dummy image: {dummy_image_path}")

    # --- Initialize and Predict ---
    gdino_wrapper = None
    try:
        gdino_wrapper = GroundingDINOModel(config_path=CONFIG_PATH,
                                           checkpoint_path=CHECKPOINT_PATH,
                                           device=DEVICE)
        # Get the raw model instance
        gdino_model_instance = gdino_wrapper.get_model()

        if gdino_model_instance:
            print(
                f"Successfully loaded GroundingDINO model instance: {type(gdino_model_instance)}")

            # --- Prediction Logic (moved from predict method) ---
            image = cv2.imread(dummy_image_path)
            if image is None:
                raise FileNotFoundError("Could not load dummy test image.")

            prompt = "green box . red circle"
            box_thresh = 0.35
            text_thresh = 0.25
            print(f"\nRunning prediction logic with prompt: '{prompt}'")

            # 1. Preprocess Image (RGB, Tensor)
            image_rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
            image_tensor = torch.from_numpy(image_rgb).permute(
                2, 0, 1).unsqueeze(0).float().to(gdino_wrapper.device)

            # 2. Call library predict function
            # Ensure gdino_predict is imported if GROUNDINGDINO_AVAILABLE is True
            if GROUNDINGDINO_AVAILABLE:
                try:
                    boxes, logits, phrases = gdino_predict(
                        model=gdino_model_instance,
                        image=image_tensor,  # Pass tensor
                        caption=prompt,
                        box_threshold=box_thresh,
                        text_threshold=text_thresh,
                        device=gdino_wrapper.device
                    )
                except Exception as e:
                    print(f"Error during gdino_predict call: {e}")
                    boxes, logits, phrases = None, None, None
            else:
                print("GroundingDINO library not available, cannot predict.")
                boxes, logits, phrases = None, None, None

            # 3. Postprocess to sv.Detections
            detections = None
            if boxes is not None and logits is not None and len(boxes) > 0:
                xyxy = boxes.cpu().numpy()
                confidence = logits.cpu().numpy()
                class_id = np.zeros(len(xyxy), dtype=int)
                detections = sv.Detections(
                    xyxy=xyxy, confidence=confidence, class_id=class_id)
                detections.data['text_prompt'] = phrases
                detections.data['box_threshold'] = [
                    box_thresh] * len(detections)
                detections.data['text_threshold'] = [
                    text_thresh] * len(detections)
                print(
                    f"Prediction logic successful. Found {len(detections)} detections.")
                print(detections)
                print(detections.data)
            elif boxes is not None:  # Predict ran but found nothing
                print("Prediction logic ran but returned no detections.")
                detections = sv.Detections.empty()
            else:  # Prediction failed
                print("Prediction logic failed.")

            # Visualize if detections were found
            if detections is not None and len(detections) > 0:
                box_annotator = sv.BoxAnnotator()
                labels = [
                    f"{phrase} ({conf:.2f})"
                    for phrase, conf in zip(detections.data['text_prompt'], detections.confidence)
                ]
                annotated_img = box_annotator.annotate(
                    scene=image.copy(), detections=detections, labels=labels)
                cv2.imshow("GroundingDINO Example Test", annotated_img)
                print("\nDisplaying detection results. Press any key to close...")
                cv2.waitKey(0)

    except FileNotFoundError as e:
        print(
            f"Error: {e}. Please provide valid paths to GroundingDINO config/weights.")
    except ImportError as e:
        print(
            f"ImportError: {e}. Please ensure GroundingDINO and its dependencies are installed.")
    except Exception as e:
        import traceback
        print(f"An unexpected error occurred: {e}")
        traceback.print_exc()
    finally:
        print("\n--- GroundingDINO Wrapper Test Finished ---")
        cv2.destroyAllWindows()
        # Clean up dummy image
        if os.path.exists(dummy_image_path):
            os.remove(dummy_image_path)
