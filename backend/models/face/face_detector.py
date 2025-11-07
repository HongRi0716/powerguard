# Face detector implementation using MediaPipe

import cv2
import mediapipe as mp
import numpy as np
import logging
import supervision as sv # Using supervision for bounding boxes

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

class FaceDetector:
    """Detects faces in an image using MediaPipe Face Detection."""
    def __init__(self, model_selection=0, min_detection_confidence=0.5):
        """
        Initializes the MediaPipe Face Detector.

        Args:
            model_selection (int): 0 for short-range model (<2m), 1 for full-range model (<5m).
            min_detection_confidence (float): Minimum confidence value for detections.
        """
        try:
            self.mp_face_detection = mp.solutions.face_detection
            self.face_detection = self.mp_face_detection.FaceDetection(
                model_selection=model_selection,
                min_detection_confidence=min_detection_confidence
            )
            # Helper for drawing detections (optional)
            # self.mp_drawing = mp.solutions.drawing_utils 
            logging.info(f"MediaPipe Face Detection initialized (model={model_selection}, conf={min_detection_confidence}).")
        except AttributeError:
            logging.error("Failed to initialize MediaPipe Face Detection. Is mediapipe installed correctly?")
            raise ImportError("MediaPipe components not found.")
        except Exception as e:
            logging.exception(f"Error initializing MediaPipe Face Detection: {e}")
            raise

    def detect(self, image_bgr: np.ndarray) -> sv.Detections:
        """
        Detects faces in the provided BGR image.

        Args:
            image_bgr (np.ndarray): The input image in BGR format.

        Returns:
            sv.Detections: Detections object containing bounding boxes (xyxy) and confidence scores 
                           for the detected faces. Returns empty Detections if no faces found or on error.
        """
        if image_bgr is None or image_bgr.size == 0:
            logging.warning("FaceDetector received an empty image.")
            return sv.Detections.empty()
            
        image_rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
        # To improve performance, optionally mark the image as not writeable to pass by reference.
        image_rgb.flags.writeable = False
        results = self.face_detection.process(image_rgb)
        image_rgb.flags.writeable = True # Make it writeable again if needed elsewhere

        detections_list = []
        confidence_list = []

        if results.detections:
            img_h, img_w, _ = image_bgr.shape
            for detection in results.detections:
                # Extract bounding box and confidence
                # MediaPipe returns relative bounding box coordinates
                bbox_relative = detection.location_data.relative_bounding_box
                
                # Convert relative coordinates to absolute pixel values (xyxy)
                xmin = max(0, int(bbox_relative.xmin * img_w))
                ymin = max(0, int(bbox_relative.ymin * img_h))
                width = int(bbox_relative.width * img_w)
                height = int(bbox_relative.height * img_h)
                xmax = min(img_w, xmin + width)
                ymax = min(img_h, ymin + height)
                
                if width <= 0 or height <= 0: continue # Skip invalid boxes
                    
                xyxy = np.array([xmin, ymin, xmax, ymax])
                confidence = detection.score[0] # Score is typically a list with one value
                
                detections_list.append(xyxy)
                confidence_list.append(confidence)
                
                # --- Optional: Extract Keypoints --- 
                # keypoints = detection.location_data.relative_keypoints
                # nose_tip = self._get_keypoint_coords(keypoints[self.mp_face_detection.FaceKeyPoint.NOSE_TIP], img_w, img_h)
                # left_eye = self._get_keypoint_coords(keypoints[self.mp_face_detection.FaceKeyPoint.LEFT_EYE], img_w, img_h)
                # ... etc.
                # --- End Keypoints --- 

        if not detections_list:
            # logging.debug("No faces detected.")
            return sv.Detections.empty()

        # Create supervision Detections object
        return sv.Detections(xyxy=np.array(detections_list),
                            confidence=np.array(confidence_list))
                            
    # --- Optional: Helper for keypoints --- 
    # def _get_keypoint_coords(self, keypoint, img_w, img_h):
    #     """Converts relative keypoint coords to absolute pixel coords."""
    #     return self.mp_drawing._normalized_to_pixel_coordinates(keypoint.x, keypoint.y, img_w, img_h)
    # --- End Helper --- 

    def close(self):
        """Closes the face detection session (releases resources)."""
        logging.info("Closing MediaPipe Face Detection.")
        self.face_detection.close()

    def __del__(self):
        # Ensure resources are released when the object is garbage collected
        # Note: Calling close() here might not be strictly necessary if 
        # the mediapipe object handles its cleanup, but it's safer.
        try:
            self.close()
        except Exception:
            pass # Ignore errors during garbage collection cleanup

# Example Usage
if __name__ == '__main__':
    import os
    
    # Create a dummy image with a face-like shape (or use a real image)
    dummy_image_path = "./dummy_face_test.png"
    img_h, img_w = 480, 640
    dummy_img = np.full((img_h, img_w, 3), (100, 100, 100), dtype=np.uint8) # Gray background
    # Draw a face-like ellipse
    center_x, center_y = img_w // 2, img_h // 2
    axes_major, axes_minor = img_h // 4, img_w // 6
    cv2.ellipse(dummy_img, (center_x, center_y), (axes_minor, axes_major), 0, 0, 360, (200, 200, 220), -1)
    # Draw eyes (simple circles)
    eye_y = center_y - axes_major // 3
    eye_offset_x = axes_minor // 2
    cv2.circle(dummy_img, (center_x - eye_offset_x, eye_y), 10, (0, 0, 0), -1)
    cv2.circle(dummy_img, (center_x + eye_offset_x, eye_y), 10, (0, 0, 0), -1)
    cv2.imwrite(dummy_image_path, dummy_img)
    print(f"Created dummy image: {dummy_image_path}")
    
    face_detector = None
    try:
        print("\n--- Initializing Face Detector ---")
        face_detector = FaceDetector(min_detection_confidence=0.3)
        
        print(f"\n--- Loading Image: {dummy_image_path} ---")
        image = cv2.imread(dummy_image_path)
        if image is None:
            raise FileNotFoundError(f"Failed to load image: {dummy_image_path}")
            
        print("\n--- Detecting Faces ---")
        start_time = cv2.getTickCount()
        detections = face_detector.detect(image)
        end_time = cv2.getTickCount()
        processing_time_ms = (end_time - start_time) / cv2.getTickFrequency() * 1000
        
        if len(detections) > 0:
            print(f"Detected {len(detections)} face(s) in {processing_time_ms:.2f} ms.")
            print(f"Detections: {detections}")
            
            # Visualize results
            box_annotator = sv.BoxAnnotator(thickness=2)
            label_annotator = sv.LabelAnnotator(text_scale=0.5, text_thickness=1, text_padding=3)
            labels = [f"Face {i} ({conf:.2f})" for i, conf in enumerate(detections.confidence)]
            annotated_image = box_annotator.annotate(image.copy(), detections)
            annotated_image = label_annotator.annotate(annotated_image, detections, labels)
            
            cv2.imshow("Face Detection Result", annotated_image)
            print("Displaying results. Press any key to exit.")
            cv2.waitKey(0)
        else:
            print(f"No faces detected ({processing_time_ms:.2f} ms).")
            cv2.imshow("Face Detection Result (None)", image)
            print("Displaying original image. Press any key to exit.")
            cv2.waitKey(0)

    except ImportError as e:
         print(f"ImportError: {e}. Please install mediapipe.")
    except FileNotFoundError as e:
         print(f"Error: {e}")
    except Exception as e:
         import traceback
         print(f"An unexpected error occurred: {e}")
         traceback.print_exc()
    finally:
        print("\n--- Face Detector Example Finished ---")
        if face_detector:
             face_detector.close() # Explicitly close
        cv2.destroyAllWindows()
        # Clean up dummy image
        if os.path.exists(dummy_image_path):
             try: os.remove(dummy_image_path); print("Cleaned up dummy image.")
             except Exception as e: print(f"Error cleaning dummy image: {e}") 