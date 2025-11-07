# SAM model wrapper 

import torch
import logging
import os

try:
    from segment_anything import sam_model_registry, SamPredictor, SamAutomaticMaskGenerator
except ImportError:
    logging.error("Error: `segment-anything` library not found. Please install it.")
    # Set a flag or raise an error to prevent further issues
    sam_model_registry = None 

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

class SamModelWrapper:
    """Loads and holds the SAM model using the official registry."""
    def __init__(self, model_type="vit_h", checkpoint_path=None, device="cuda"):
        """
        Initializes and loads the SAM model.

        Args:
            model_type (str): Type of SAM model (e.g., 'vit_h', 'vit_l', 'vit_b').
            checkpoint_path (str): Path to the SAM model checkpoint file.
            device (str): Device to load the model onto ('cuda' or 'cpu'). Auto-switches to 'cpu' if cuda is unavailable.
        """
        if sam_model_registry is None:
             raise ImportError("`segment-anything` library is required but not installed.")
             
        self.model_type = model_type
        self.checkpoint_path = checkpoint_path
        self.device = device if torch.cuda.is_available() else "cpu"
        if device == "cuda" and not torch.cuda.is_available():
            logging.warning("CUDA specified but not available. Switching to CPU.")
        
        self.model = self._load_model()

        if self.model:
             logging.info(f"SAM model ('{model_type}') loaded successfully from '{checkpoint_path}' onto {self.device}.")
             # Initialize predictor and generator after model loading
             self.predictor = SamPredictor(self.model)
             logging.info("SamPredictor initialized.")
             # Allow passing generator args via config (although not explicitly passed here yet)
             # amg_kwargs = sam_config.get('automask_args', {}) # Example if config was passed
             self.automask_generator = SamAutomaticMaskGenerator(self.model)
             logging.info("SamAutomaticMaskGenerator initialized.")
        else:
            # Error logged in _load_model
            # Optionally raise an exception here if loading failure is critical
             raise RuntimeError(f"Failed to load SAM model ('{model_type}'). Check logs for details.")

    def _load_model(self):
        """Loads the SAM model from the registry using the provided checkpoint."""
        if not self.checkpoint_path:
            logging.error("SAM checkpoint path is required but not provided.")
            return None
        if not os.path.exists(self.checkpoint_path):
            logging.error(f"SAM checkpoint file not found at '{self.checkpoint_path}'.")
            return None
            
        logging.info(f"Attempting to load SAM model: {self.model_type} from {self.checkpoint_path}")
        try:
            sam = sam_model_registry[self.model_type](checkpoint=self.checkpoint_path)
            sam.to(device=self.device)
            sam.eval() # Set model to evaluation mode
            return sam
        except KeyError:
            logging.error(f"SAM model type '{self.model_type}' not found in registry. Available types: {list(sam_model_registry.keys())}")
            return None
        except Exception as e:
            logging.exception(f"An unexpected error occurred while loading SAM model: {e}") # Use logging.exception to include traceback
            return None

    def get_model(self):
        """Returns the loaded SAM model."""
        return self.model

    def get_predictor(self):
        """Returns the initialized SamPredictor instance."""
        return self.predictor

    def get_automask_generator(self):
        """Returns the initialized SamAutomaticMaskGenerator instance."""
        return self.automask_generator

# Example usage:
if __name__ == '__main__':
    # IMPORTANT: Replace with the ACTUAL path to your downloaded SAM checkpoint
    # You can download checkpoints from the official Segment Anything repository
    # https://github.com/facebookresearch/segment-anything#model-checkpoints
    DUMMY_CHECKPOINT_FOR_TESTING = './sam_vit_h_4b8939.pth' # Adjust name as needed
    MODEL_TYPE_FOR_TESTING = 'vit_h' # Should match the checkpoint

    # Create a dummy checkpoint file ONLY if the real one doesn't exist, 
    # just to allow the example to run without immediate file error. 
    # The loading will still likely fail if segment-anything is installed.
    created_dummy = False
    if not os.path.exists(DUMMY_CHECKPOINT_FOR_TESTING):
        print(f"Warning: Real checkpoint '{DUMMY_CHECKPOINT_FOR_TESTING}' not found.")
        print(f"Creating dummy file for placeholder testing. Loading will likely fail if library is installed.")
        try:
            with open(DUMMY_CHECKPOINT_FOR_TESTING, 'w') as f:
                 f.write('dummy checkpoint data')
            created_dummy = True
            print(f"Created dummy checkpoint: {DUMMY_CHECKPOINT_FOR_TESTING}")
        except Exception as e:
             print(f"Could not create dummy checkpoint: {e}")

    try:
        print("\n--- Testing SamModelWrapper ---")
        # Test loading (will use placeholder logic if segment-anything not installed or checkpoint wrong)
        sam_wrapper = SamModelWrapper(model_type=MODEL_TYPE_FOR_TESTING,
                                    checkpoint_path=DUMMY_CHECKPOINT_FOR_TESTING,
                                    device='cuda') # Attempts CUDA, falls back to CPU if needed
        model = sam_wrapper.get_model()
        predictor = sam_wrapper.get_predictor()
        generator = sam_wrapper.get_automask_generator()
        
        if model:
            print(f"Successfully got model object (type: {type(model)}, device: {sam_wrapper.device})")
            # Check if it's a real model (simple check)
            if hasattr(model, 'image_encoder'):
                 print("Model appears to be a valid SAM model.")
            else:
                 print("Model object does not look like a standard SAM model (might be placeholder).")
            if predictor:
                print(f"Got SamPredictor instance: {type(predictor)}")
            else:
                print("Failed to get SamPredictor instance.")
            if generator:
                print(f"Got SamAutomaticMaskGenerator instance: {type(generator)}")
            else:
                print("Failed to get SamAutomaticMaskGenerator instance.")
        else:
             print("Failed to get model object.")

    except ImportError as e:
         print(f"ImportError: {e}")
    except RuntimeError as e:
         print(f"RuntimeError: {e}") # Catch loading failure
    except Exception as e:
         print(f"An unexpected error occurred in example usage: {e}")
    finally:
        # Clean up dummy file if it was created by this script
        if created_dummy and os.path.exists(DUMMY_CHECKPOINT_FOR_TESTING):
             try:
                 os.remove(DUMMY_CHECKPOINT_FOR_TESTING)
                 print(f"Cleaned up dummy checkpoint: {DUMMY_CHECKPOINT_FOR_TESTING}")
             except Exception as e:
                  print(f"Error cleaning up dummy checkpoint: {e}") 