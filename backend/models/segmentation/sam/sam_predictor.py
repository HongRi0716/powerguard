# SAM predictor wrapper

import numpy as np
import cv2
import logging
import torch

try:
    from segment_anything import SamPredictor
except ImportError:
    logging.error("Error: `segment-anything` library not found. Please install it.")
    SamPredictor = None # Set to None if import fails

# Configure logging (can potentially share logger instance across modules)
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

class SamPredictorWrapper:
    """Wraps the SamPredictor for easier use within the application pipeline."""
    def __init__(self, sam_model):
        """
        Initializes the predictor.

        Args:
            sam_model: A loaded SAM model object (e.g., from SamModelWrapper.get_model()).
        """
        if SamPredictor is None:
             raise ImportError("`segment-anything` library is required but not installed.")
        if sam_model is None:
             raise ValueError("A loaded SAM model instance must be provided.")
             
        try:
            self.predictor = SamPredictor(sam_model)
            self.model_device = sam_model.device # Store device from model
            logging.info(f"SamPredictor initialized successfully on device {self.model_device}.")
            self.image_set = False
            self.original_image_size = None
            self.input_image_size = None
        except Exception as e:
            logging.exception("Failed to initialize SamPredictor.")
            raise RuntimeError("Could not initialize SamPredictor.") from e

    def set_image(self, image_bgr):
        """
        Sets the image for the predictor, handling color conversion and potential errors.

        Args:
            image_bgr (np.ndarray): The input image in BGR format (standard OpenCV format).
        """
        if not isinstance(image_bgr, np.ndarray):
             logging.error("Invalid image provided to set_image. Expected NumPy array.")
             self.image_set = False
             return False

        try:
            # SAM expects RGB format
            image_rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
            self.original_image_size = image_bgr.shape[:2] # (H, W)
            
            logging.debug(f"Setting image in predictor. Original size: {self.original_image_size}")
            self.predictor.set_image(image_rgb)
            self.input_image_size = self.predictor.input_size # Store the size SAM used (after transforms)
            self.image_set = True
            logging.debug(f"Image set successfully. Input size for SAM: {self.input_image_size}")
            return True
        except Exception as e:
            logging.exception(f"Error setting image in SamPredictor: {e}")
            self.image_set = False
            return False

    def predict(self, point_coords=None, point_labels=None, box=None, mask_input=None, multimask_output=True, return_logits=False):
        """
        Runs prediction using the SamPredictor.

        Args:
            point_coords (np.ndarray | None): Point prompts, shape (N, 2).
            point_labels (np.ndarray | None): Labels for point prompts, shape (N,). 1=foreground, 0=background.
            box (np.ndarray | None): Box prompt, shape (4,). XYXY format.
            mask_input (np.ndarray | None): Mask prompt, shape (1, H, W).
            multimask_output (bool): Whether to return multiple masks.
            return_logits (bool): Whether to return raw logits.

        Returns:
            tuple: (masks, scores, logits) 
                   masks (np.ndarray): Predicted masks, shape (num_masks, H, W).
                   scores (np.ndarray): Confidence scores for masks, shape (num_masks,).
                   logits (np.ndarray): Raw logit outputs, shape (num_masks, H, W).
            Returns (None, None, None) if prediction fails or image not set.
        """
        if not self.image_set:
            logging.error("Prediction attempted before setting image.")
            return None, None, None

        # Ensure inputs are NumPy arrays if provided (SamPredictor expects NumPy)
        if point_coords is not None:
            point_coords = np.array(point_coords)
        if point_labels is not None:
            point_labels = np.array(point_labels)
        if box is not None:
            box = np.array(box)
        if mask_input is not None:
            mask_input = np.array(mask_input)

        try:
            masks, scores, logits = self.predictor.predict(
                point_coords=point_coords,
                point_labels=point_labels,
                box=box,
                mask_input=mask_input,
                multimask_output=multimask_output,
                return_logits=return_logits,
            )
            logging.debug(f"Prediction successful. Got {masks.shape[0]} masks.")
            return masks, scores, logits
        except Exception as e:
            logging.exception(f"Error during SamPredictor.predict: {e}")
            return None, None, None
            
    def reset_image(self):
        """Resets the predictor state, clearing the set image."""
        # While SamPredictor doesn't have an explicit reset, 
        # setting image_set to False achieves a similar goal for our wrapper.
        self.image_set = False
        self.original_image_size = None
        self.input_image_size = None
        logging.debug("Predictor state reset (image cleared).")

    @property
    def is_image_set(self):
        return self.image_set

# Example Usage (requires a loaded model from SamModelWrapper and an image)
if __name__ == '__main__':
    from sam_model import SamModelWrapper # Import the model wrapper
    import os

    # --- Configuration --- 
    # Use the same dummy checkpoint logic as in sam_model.py for consistency
    DUMMY_CHECKPOINT_FOR_TESTING = './sam_vit_h_4b8939.pth' # Adjust name as needed
    MODEL_TYPE_FOR_TESTING = 'vit_h' 
    DEVICE = 'cuda' # or 'cpu'

    # Create a simple dummy image for testing
    dummy_image_path = "./dummy_image_sam_test.png"
    img_height, img_width = 150, 200
    dummy_img = np.zeros((img_height, img_width, 3), dtype=np.uint8)
    # Draw a white rectangle in the middle
    cv2.rectangle(dummy_img, (img_width // 4, img_height // 4), 
                  (3 * img_width // 4, 3 * img_height // 4), (255, 255, 255), -1)
    cv2.imwrite(dummy_image_path, dummy_img)
    print(f"Created dummy image: {dummy_image_path}")

    # --- Create Dummy Checkpoint (if real one missing) ---
    created_dummy_checkpoint = False
    if not os.path.exists(DUMMY_CHECKPOINT_FOR_TESTING):
        print(f"Warning: Real checkpoint '{DUMMY_CHECKPOINT_FOR_TESTING}' not found.")
        print("Creating dummy file for placeholder testing.")
        try:
            with open(DUMMY_CHECKPOINT_FOR_TESTING, 'w') as f: f.write('dummy')
            created_dummy_checkpoint = True
            print(f"Created dummy checkpoint: {DUMMY_CHECKPOINT_FOR_TESTING}")
        except Exception as e:
             print(f"Could not create dummy checkpoint: {e}")

    # --- Test --- 
    sam_model = None
    predictor_wrapper = None
    try:
        print("\n--- Loading Model ---")
        sam_wrapper = SamModelWrapper(model_type=MODEL_TYPE_FOR_TESTING, 
                                    checkpoint_path=DUMMY_CHECKPOINT_FOR_TESTING,
                                    device=DEVICE)
        sam_model = sam_wrapper.get_model()

        if sam_model and SamPredictor is not None:
            print("\n--- Initializing Predictor ---")
            predictor_wrapper = SamPredictorWrapper(sam_model)
            
            print("\n--- Loading and Setting Image ---")
            image = cv2.imread(dummy_image_path)
            if image is None:
                 raise FileNotFoundError(f"Could not read dummy image: {dummy_image_path}")
            
            success = predictor_wrapper.set_image(image)
            if success:
                 print("Image set successfully.")
                 print(f"Original Image Size: {predictor_wrapper.original_image_size}")
                 print(f"Input Image Size (to SAM): {predictor_wrapper.input_image_size}")
                 
                 # --- Example Prediction (using a point in the white box) ---
                 center_point = np.array([[img_width // 2, img_height // 2]])
                 center_label = np.array([1]) # Foreground point
                 
                 print("\n--- Running Prediction (Point Prompt) ---")
                 masks, scores, logits = predictor_wrapper.predict(
                     point_coords=center_point,
                     point_labels=center_label,
                     multimask_output=True, # Get multiple plausible masks
                 )
                 
                 if masks is not None:
                     print(f"Prediction successful! Got {masks.shape[0]} masks.")
                     print(f"Mask shape: {masks.shape}") # (num_masks, H, W)
                     print(f"Scores: {scores}")
                     # You would typically select the mask with the highest score
                     best_mask_idx = np.argmax(scores)
                     best_mask = masks[best_mask_idx]
                     print(f"Best mask score: {scores[best_mask_idx]:.4f}")
                     
                     # --- Visualize the best mask (Optional) ---
                     mask_viz = (best_mask * 255).astype(np.uint8) # Convert boolean to uint8
                     cv2.imshow("Original Image", image)
                     cv2.imshow("Best Predicted Mask", mask_viz)
                     print("Displaying original image and best mask. Press any key to close.")
                     cv2.waitKey(0)
                     cv2.destroyWindow("Best Predicted Mask") # Close only mask window
                     
                 else:
                     print("Prediction failed.")
                     
                 # --- Example Prediction (using a bounding box around the white box) ---
                 box_coords = np.array([img_width // 4, img_height // 4, 3 * img_width // 4, 3 * img_height // 4])
                 print("\n--- Running Prediction (Box Prompt) ---")
                 masks_box, scores_box, _ = predictor_wrapper.predict(box=box_coords, multimask_output=False)
                 
                 if masks_box is not None:
                     print(f"Box prediction successful! Got {masks_box.shape[0]} mask(s). Score: {scores_box[0]:.4f}")
                     cv2.imshow("Box Predicted Mask", (masks_box[0] * 255).astype(np.uint8))
                     print("Displaying box mask. Press any key to close.")
                     cv2.waitKey(0)
                     cv2.destroyAllWindows()
                 else:
                     print("Box prediction failed.")
                 
            else:
                print("Failed to set image in predictor.")
                
        else:
            if sam_model is None:
                 print("Skipping predictor test because SAM model failed to load.")
            if SamPredictor is None:
                 print("Skipping predictor test because `segment-anything` library is not installed.")
                 

    except ImportError as e:
         print(f"ImportError: {e}")
    except RuntimeError as e:
         print(f"RuntimeError: {e}")
    except FileNotFoundError as e:
         print(f"FileNotFoundError: {e}")
    except Exception as e:
         import traceback
         print(f"An unexpected error occurred in example usage: {e}")
         traceback.print_exc()
    finally:
        print("\n--- Cleanup ---")
        cv2.destroyAllWindows()
        # Clean up dummy checkpoint if created
        if created_dummy_checkpoint and os.path.exists(DUMMY_CHECKPOINT_FOR_TESTING):
             try:
                 os.remove(DUMMY_CHECKPOINT_FOR_TESTING)
                 print(f"Cleaned up dummy checkpoint: {DUMMY_CHECKPOINT_FOR_TESTING}")
             except Exception as e:
                  print(f"Error cleaning up dummy checkpoint: {e}")
        # Clean up dummy image
        if os.path.exists(dummy_image_path):
             try:
                 os.remove(dummy_image_path)
                 print(f"Cleaned up dummy image: {dummy_image_path}")
             except Exception as e:
                  print(f"Error cleaning up dummy image: {e}") 