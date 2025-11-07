# ID association module (linking tracker_id and face_id)

import logging
import numpy as np
import supervision as sv
import cv2
import json
import os
import glob

from models.face.face_detector import FaceDetector
from models.face.face_recognizer import FaceRecognizer, FACE_ID_UNKNOWN, FACE_ID_UNAUTHORIZED

logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s - %(levelname)s - %(message)s')

# --- Configuration for Association ---
# How much overlap is needed to associate a detected face with a tracked person bbox
MIN_FACE_TRACK_IOU = 0.4
# How much margin to add around the tracked bbox when cropping for face detection
# (can help if bbox is tight, but increases processing area). Value is factor of bbox size.
# Set to 0 for no margin.
CROP_MARGIN_FACTOR = 0.1


class IdAssociationModule:
    """Associates tracker IDs with face IDs using detection and recognition."""

    def __init__(self, face_detector: FaceDetector, face_recognizer: FaceRecognizer,
                 metadata_path: str | None = None):
        """
        Initializes the ID Association Module.

        Args:
            face_detector (FaceDetector): Initialized face detector.
            face_recognizer (FaceRecognizer): Initialized face recognizer.
            metadata_path (str | None): Path to the JSON file containing face metadata.
        """
        self.face_detector = face_detector
        self.face_recognizer = face_recognizer
        self.metadata_path = metadata_path

        # Stores the latest known identity information for each active track ID
        # Format: { tracker_id: {'face_id': str, 'confidence': float | None, 'similarity': float, 'last_seen_frame': int} }
        self.track_identity_map = {}
        self.current_frame_index = 0  # Keep track of frames for staleness

        # Load metadata
        self.person_metadata = self._load_metadata()

        logging.info("IdAssociationModule initialized.")
        if self.person_metadata:
            logging.info(
                f"Loaded metadata for {len(self.person_metadata)} face IDs.")

    def _load_metadata(self) -> dict:
        """Loads face metadata from the JSON file."""
        metadata = {}
        if not self.metadata_path:
            logging.info("No face metadata file provided.")
            return metadata
        if not os.path.exists(self.metadata_path):
            logging.warning(
                f"Face metadata file not found: {self.metadata_path}")
            return metadata

        try:
            logging.info(f"Loading face metadata from: {self.metadata_path}")
            with open(self.metadata_path, 'r') as f:
                metadata = json.load(f)
        except json.JSONDecodeError as e:
            logging.error(
                f"Error decoding JSON from metadata file {self.metadata_path}: {e}")
            return {}
        except Exception as e:
            logging.exception(
                f"Error loading metadata file {self.metadata_path}: {e}")
            return {}

        return metadata

    def process_frame(self, frame_bgr: np.ndarray, tracked_detections: sv.Detections):
        """
        Processes a frame to detect faces within tracked bounding boxes and associate identities.

        Args:
            frame_bgr (np.ndarray): The current video frame.
            tracked_detections (sv.Detections): Detections from the tracker, must include `tracker_id`.

        Returns:
            sv.Detections: The input `tracked_detections` object, potentially updated with
                           `face_id`, `face_confidence`, and `face_box` in the `.data` attribute.
        """
        self.current_frame_index += 1
        if len(tracked_detections) == 0:
            return tracked_detections  # Nothing to associate

        # Ensure data dictionary exists for all detections
        if not hasattr(tracked_detections, 'data') or tracked_detections.data is None:
            tracked_detections.data = {}
        # Initialize default face info for all tracks in this frame
        tracked_detections.data['face_id'] = [
            FACE_ID_UNKNOWN] * len(tracked_detections)
        tracked_detections.data['face_confidence'] = [
            None] * len(tracked_detections)
        tracked_detections.data['face_box'] = [None] * len(tracked_detections)
        tracked_detections.data['face_similarity'] = [
            None] * len(tracked_detections)  # Added similarity field
        # Initialize empty metadata fields for this frame
        # Get keys from the first metadata entry (if any) or use defaults?
        # For simplicity, let's not pre-initialize all possible meta keys here.
        # We'll add them dynamically based on the matched face_id.

        # 1. Detect all faces in the current frame
        face_detections = self.face_detector.detect(frame_bgr)
        if len(face_detections) == 0:
            logging.debug("No faces detected in the frame.")
            # Assign previous known IDs if available
            self._assign_stale_identities(tracked_detections)
            return tracked_detections

        # 2. Match detected faces to tracked person bounding boxes using IoU
        try:
            iou_matrix = sv.detection.utils.calculate_iou(
                tracked_detections, face_detections)
            # iou_matrix shape: (num_tracks, num_faces)
        except Exception as e:
            logging.exception(
                f"Error calculating IoU between tracks and faces: {e}")
            self._assign_stale_identities(tracked_detections)
            return tracked_detections  # Return with unknowns if IoU fails

        # Find best face match for each track (if IoU is sufficient)
        # Using argmax assumes one face per track box for simplicity, could be enhanced
        # Index of best matching face for each track
        best_face_match_index = np.argmax(iou_matrix, axis=1)
        # IoU value of that best match
        best_face_match_iou = np.max(iou_matrix, axis=1)

        processed_face_indices = set()  # Keep track of faces already assigned to a track

        for i, track_id in enumerate(tracked_detections.tracker_id):
            face_idx = best_face_match_index[i]
            iou = best_face_match_iou[i]

            # Check if this face provides a good enough match and hasn't been assigned yet
            if iou >= MIN_FACE_TRACK_IOU and face_idx not in processed_face_indices:
                logging.debug(
                    f"Track {track_id}: Found potential face match (Face Index: {face_idx}, IoU: {iou:.2f})")
                processed_face_indices.add(face_idx)  # Mark face as used

                face_box_xyxy = face_detections.xyxy[face_idx]
                # Crop the face region for recognition
                xmin, ymin, xmax, ymax = face_box_xyxy.astype(int)
                face_crop = frame_bgr[ymin:ymax, xmin:xmax]

                if face_crop.size == 0:
                    logging.warning(
                        f"Track {track_id}: Face crop resulted in empty image (Box: {face_box_xyxy}). Skipping recognition.")
                    face_id = FACE_ID_UNKNOWN
                    face_confidence = None
                else:
                    # 3. Extract embedding for the detected face
                    # Ensure the cropped face is suitable for the recognizer
                    embedding = self.face_recognizer.get_embedding(face_crop)

                    if embedding is None:
                        logging.debug(
                            f"Could not extract embedding for face in track {track_id}")
                        face_id = FACE_ID_UNKNOWN
                        similarity_score = 0.0
                    else:
                        # 4. Compare embedding with database
                        face_id, similarity_score = self.face_recognizer.compare_face(
                            embedding)
                        logging.debug(
                            f"Face recognition result for track {track_id}: ID='{face_id}', Score={similarity_score:.4f}")

                # Store results in the map for this track ID (including similarity)
                # Also update last seen frame
                self.track_identity_map[track_id] = {
                    'face_id': face_id,
                    'confidence': face_confidence,  # Face detector confidence
                    'similarity': similarity_score,  # Recognizer similarity
                    'last_seen_frame': self.current_frame_index  # Update last seen time
                }

                # 5. Assign results back to the detections object
                tracked_detections.data['face_id'][i] = face_id
                # Detector confidence
                tracked_detections.data['face_confidence'][i] = face_confidence
                # Recognizer similarity
                tracked_detections.data['face_similarity'][i] = similarity_score
                # Store the detected face box
                tracked_detections.data['face_box'][i] = face_box_xyxy

                # 6. Add metadata based on recognized face_id
                self._assign_metadata(tracked_detections, i, face_id)

            else:
                # No good face match found for this track in this frame
                logging.debug(
                    f"Track {track_id}: No suitable face match found (Best IoU: {iou:.2f}, Best Face Idx: {face_idx}, Processed: {face_idx in processed_face_indices})")
                # Try to assign stale identity if recently seen
                if track_id in self.track_identity_map:
                    stale_data = self.track_identity_map[track_id]
                    # Example: Keep identity if seen within last N frames (e.g., 30 frames)
                    if self.current_frame_index - stale_data['last_seen_frame'] < 30:
                        logging.debug(
                            f"Track {track_id}: Assigning stale identity '{stale_data['face_id']}' (last seen {self.current_frame_index - stale_data['last_seen_frame']} frames ago)")
                        # Assign stale identity
                        stale_face_id = stale_data['face_id']
                        tracked_detections.data['face_id'][i] = stale_face_id
                        # Can keep stale confidence or set to None
                        tracked_detections.data['face_confidence'][i] = stale_data['confidence']
                        # Keep stale similarity
                        tracked_detections.data['face_similarity'][i] = stale_data.get(
                            'similarity')  # Use .get for safety
                        # No current face box
                        tracked_detections.data['face_box'][i] = None
                        # Assign stale metadata
                        self._assign_metadata(
                            tracked_detections, i, stale_face_id)
                    else:
                        logging.debug(
                            f"Track {track_id}: Stale identity '{stale_data['face_id']}' too old. Reverting to Unknown.")
                        # Identity considered lost, keep UNKNOWN. Assign default/unknown metadata.
                        self._assign_metadata(
                            tracked_detections, i, FACE_ID_UNKNOWN)
                else:
                    # No history for this track ID, remains UNKNOWN. Assign default/unknown metadata.
                    self._assign_metadata(
                        tracked_detections, i, FACE_ID_UNKNOWN)
                    pass

        # Optional: Clean up old entries from track_identity_map for IDs no longer tracked
        self._cleanup_stale_tracks(tracked_detections.tracker_id)

        return tracked_detections

    def _assign_stale_identities(self, tracked_detections: sv.Detections):
        """Assigns previously known identities if they are not too old."""
        logging.debug(
            "Assigning stale identities as no faces were detected or IoU failed.")
        # Should not happen if process_frame called
        if not hasattr(tracked_detections, 'data'):
            return

        for i, track_id in enumerate(tracked_detections.tracker_id):
            if track_id in self.track_identity_map:
                stale_data = self.track_identity_map[track_id]
                # Staleness threshold
                if self.current_frame_index - stale_data.get('last_seen_frame', -100) < 30:
                    stale_face_id = stale_data['face_id']
                    tracked_detections.data['face_id'][i] = stale_face_id
                    tracked_detections.data['face_confidence'][i] = stale_data.get(
                        'confidence')
                    tracked_detections.data['face_similarity'][i] = stale_data.get(
                        'similarity')
                    tracked_detections.data['face_box'][i] = None
                    # Assign stale metadata
                    self._assign_metadata(tracked_detections, i, stale_face_id)
                else:
                    # Stale info too old, assign default/unknown metadata
                    self._assign_metadata(
                        tracked_detections, i, FACE_ID_UNKNOWN)
            else:
                # No stale info, assign default/unknown metadata
                self._assign_metadata(tracked_detections, i, FACE_ID_UNKNOWN)
            # else: Keep default UNKNOWN

    def _cleanup_stale_tracks(self, current_tracker_ids: np.ndarray):
        """Removes entries from the identity map for tracks that are no longer active."""
        current_set = set(current_tracker_ids)
        ids_to_remove = [
            tid for tid in self.track_identity_map if tid not in current_set]
        if ids_to_remove:
            logging.info(
                f"Cleaning up identity map for inactive track IDs: {ids_to_remove}")
            for tid in ids_to_remove:
                del self.track_identity_map[tid]

    def reset(self):
        """Resets the internal state of the association module."""
        logging.info("Resetting IdAssociationModule state.")
        self.track_identity_map = {}
        self.current_frame_index = 0

    def _assign_metadata(self, detections: sv.Detections, index: int, face_id: str):
        """Assigns metadata from self.person_metadata to the detection at the given index."""
        # Get metadata for the specific face_id, or default to Unauthorized/Unknown if available
        person_info = self.person_metadata.get(face_id)
        if person_info is None and face_id != FACE_ID_UNKNOWN:
            # If specific ID not found, try getting default Unauthorized info
            person_info = self.person_metadata.get(FACE_ID_UNAUTHORIZED)
        if person_info is None:
            # If still no info, use a blank dict
            person_info = {}

        # Assign metadata fields to detections.data, prefixing with 'meta_'
        for key, value in person_info.items():
            meta_key = f"meta_{key}"
            if meta_key not in detections.data:
                # Initialize the list for this key if it doesn't exist
                detections.data[meta_key] = [None] * len(detections)
            # Assign the value to the specific detection index
            detections.data[meta_key][index] = value

        # Ensure standard fields exist even if no metadata found
        # (Alternatively, initialize all expected meta_* keys with None at start of process_frame)
        # Example: ensure 'meta_role' exists
        # if 'meta_role' not in detections.data:
        #      detections.data['meta_role'] = [None] * len(detections)
        # if detections.data['meta_role'][index] is None and not person_info: # If still None
        #      detections.data['meta_role'][index] = 'N/A'

    def reload_known_faces_and_metadata(self):
        """Reloads known face embeddings and metadata from disk.

        This should be called after changes are made via the Face Management UI.
        """
        logging.info("Reloading known faces and metadata...")
        # 1. Reload metadata from the JSON file
        self.person_metadata = self._load_metadata()
        logging.info(
            f"Reloaded metadata. {len(self.person_metadata)} entries loaded.")

        # 2. Instruct the FaceRecognizer to reload its embeddings
        if self.face_recognizer:
            if hasattr(self.face_recognizer, 'load_known_faces') and callable(getattr(self.face_recognizer, 'load_known_faces')):
                try:
                    self.face_recognizer.load_known_faces() # Assuming this method exists and reloads from its configured directory
                    logging.info("FaceRecognizer embeddings reloaded.")
                except Exception as e:
                    logging.exception("Error instructing FaceRecognizer to reload embeddings.")
            else:
                logging.warning("FaceRecognizer does not have a callable 'load_known_faces' method. Embeddings might be stale.")
        else:
            logging.warning("FaceRecognizer not available, cannot reload embeddings.")

        # 3. Clear the runtime identity map (optional, forces re-recognition)
        # self.track_identity_map.clear()
        # logging.info("Cleared runtime track identity map.")

    # --- Face Management Methods ---

    def add_new_known_face(self, person_name: str, image_paths: list[str], metadata_entry: dict = None) -> bool:
        """
        Adds a new person to the known faces database.
        Generates an average embedding from the provided images, saves it as a .npy file,
        and updates the metadata JSON file.

        Args:
             person_name (str): The name (ID) of the person. Should not contain invalid filename chars.
             image_paths (list[str]): List of paths to images of the person.
             metadata_entry (dict | None): Optional dictionary containing metadata for the person.

        Returns:
             bool: True if the face was added successfully, False otherwise.
        """
        logging.info(f"Attempting to add new known face: {person_name}")
        if not person_name or not image_paths:
            logging.error(
                "Cannot add face: Person name and at least one image path are required.")
            return False
        if not self.face_detector or not self.face_recognizer or not self.face_recognizer.session:
            logging.error(
                "Cannot add face: Face detector or recognizer not properly initialized.")
            return False
        if not self.face_recognizer.known_faces_dir:
            logging.error(
                "Cannot add face: Known faces directory path is not set in FaceRecognizer.")
            return False

        output_filename = f"{person_name}.npy"
        output_path = os.path.join(
            self.face_recognizer.known_faces_dir, output_filename)

        if os.path.exists(output_path):
            logging.warning(
                f"Cannot add face: Embedding file already exists for '{person_name}' at {output_path}. Use delete first if replacing.")
            return False

        person_embeddings = []
        processed_count = 0
        error_count = 0

        # Process images to get embeddings
        logging.info(
            f"Processing {len(image_paths)} images for {person_name}...")
        for img_path in image_paths:
            try:
                image = cv2.imread(img_path)
                if image is None:
                    raise ValueError("Could not read image")

                detections = self.face_detector.detect(image)
                if len(detections) != 1:
                    logging.warning(
                        f"Skipping {img_path}: Expected 1 face, found {len(detections)}.")
                    error_count += 1
                    continue

                face_box = detections.xyxy[0]
                xmin, ymin, xmax, ymax = face_box.astype(int)
                ymin, xmin = max(0, ymin), max(0, xmin)
                ymax, xmax = min(image.shape[0], ymax), min(
                    image.shape[1], xmax)
                if ymin >= ymax or xmin >= xmax:
                    raise ValueError("Invalid crop dimensions")
                face_crop = image[ymin:ymax, xmin:xmax]

                embedding = self.face_recognizer.get_embedding(face_crop)
                if embedding is not None:
                    person_embeddings.append(embedding)
                    processed_count += 1
                else:
                    logging.warning(
                        f"Skipping {img_path}: Could not extract embedding.")
                    error_count += 1

            except Exception as e:
                logging.error(
                    f"Error processing image {img_path} for {person_name}: {e}")
                error_count += 1

        # Calculate average embedding and save
        if not person_embeddings:
            logging.error(
                f"Failed to add face for {person_name}: No valid embeddings extracted from {len(image_paths)} images ({error_count} errors).")
            return False

        try:
            average_embedding = np.mean(np.array(person_embeddings), axis=0)
            norm = np.linalg.norm(average_embedding)
            if norm == 0:
                raise ValueError("Average embedding has zero norm")
            normalized_average_embedding = average_embedding / norm

            os.makedirs(self.face_recognizer.known_faces_dir, exist_ok=True)
            np.save(output_path, normalized_average_embedding)
            logging.info(
                f"Saved new embedding for '{person_name}' to {output_path} ({processed_count} images used, {error_count} errors).")

        except Exception as e:
            logging.exception(
                f"Error calculating or saving embedding for {person_name}: {e}")
            return False

        # Update metadata file
        if metadata_entry is not None and self.metadata_path:
            logging.info(f"Updating metadata file for {person_name}...")
            current_metadata = self._load_metadata()  # Reload fresh copy
            current_metadata[person_name] = metadata_entry
            try:
                with open(self.metadata_path, 'w') as f:
                    json.dump(current_metadata, f, indent=4)
                logging.info(
                    f"Successfully updated metadata file: {self.metadata_path}")
            except Exception as e:
                logging.exception(f"Error saving updated metadata file: {e}")
                # Proceed even if metadata fails? Or return False?
                # Let's proceed but log error.

        # Reload internal state
        self.reload_known_faces_and_metadata()
        return True

    def remove_known_face(self, person_name: str) -> bool:
        """
        Removes a person from the known faces database by deleting their .npy file
        and removing their entry from the metadata JSON file.

        Args:
             person_name (str): The name (ID) of the person to remove.

        Returns:
             bool: True if the face was removed successfully, False otherwise.
        """
        logging.info(f"Attempting to remove known face: {person_name}")
        if not person_name:
            logging.error("Cannot remove face: Person name is required.")
            return False
        if not self.face_recognizer or not self.face_recognizer.known_faces_dir:
            logging.error(
                "Cannot remove face: Known faces directory path is not set in FaceRecognizer.")
            return False

        output_filename = f"{person_name}.npy"
        output_path = os.path.join(
            self.face_recognizer.known_faces_dir, output_filename)

        removed_npy = False
        if os.path.exists(output_path):
            try:
                os.remove(output_path)
                logging.info(f"Removed embedding file: {output_path}")
                removed_npy = True
            except Exception as e:
                logging.exception(
                    f"Error removing embedding file {output_path}: {e}")
                return False  # Fail if we can't remove the file
        else:
            logging.warning(
                f"Embedding file for '{person_name}' not found at {output_path}. Proceeding to check metadata.")
            removed_npy = True  # Treat as success if file already gone

        # Update metadata file
        removed_meta = False
        if self.metadata_path and os.path.exists(self.metadata_path):
            current_metadata = self._load_metadata()  # Reload fresh copy
            if person_name in current_metadata:
                del current_metadata[person_name]
                try:
                    with open(self.metadata_path, 'w') as f:
                        json.dump(current_metadata, f, indent=4)
                    logging.info(
                        f"Removed '{person_name}' entry from metadata file: {self.metadata_path}")
                    removed_meta = True
                except Exception as e:
                    logging.exception(
                        f"Error saving updated metadata file after removing {person_name}: {e}")
                    # Return False if metadata save fails after npy delete?
                    # Or just warn? Let's warn for now.
            else:
                logging.warning(
                    f"Entry for '{person_name}' not found in metadata file. No changes made there.")
                removed_meta = True  # Treat as success if entry already gone
        else:
            removed_meta = True  # No metadata file to update

        # Reload internal state if anything changed
        if removed_npy or removed_meta:
            self.reload_known_faces_and_metadata()
            return True
        else:
            # Should only happen if npy didn't exist and metadata didn't exist/have key
            logging.warning(
                f"No changes made for '{person_name}' (no .npy file or metadata entry found).")
            return False  # Indicate nothing was actually removed


# Example Usage
if __name__ == '__main__':
    import os
    import shutil

    # --- Setup Dummy Components ---
    # Create dummy face images (or use real ones)
    TEST_IMG_DIR = "./temp_id_assoc_test_imgs"
    os.makedirs(TEST_IMG_DIR, exist_ok=True)
    face1_path = os.path.join(TEST_IMG_DIR, "known_person.png")
    img_known = np.random.randint(100, 200, (100, 100, 3), dtype=np.uint8)
    cv2.putText(img_known, "KNOWN", (10, 70),
                cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
    cv2.imwrite(face1_path, img_known)

    # Dummy Face Detector
    class DummyFaceDetector:
        def detect(self, image_bgr):
            # Simulate detecting a face in the top-left quadrant
            h, w, _ = image_bgr.shape
            if np.mean(image_bgr) > 10:  # Only detect if not black screen
                face_box = np.array([[10, 10, w//2 - 10, h//2 - 10]])
                confidence = np.array([0.95])
                return sv.Detections(xyxy=face_box, confidence=confidence)
            else:
                return sv.Detections.empty()

        def close(self): pass

    # Dummy Face Recognizer (needs database path for example)
    TEST_DB_DIR = "./temp_id_assoc_face_db"
    TEST_DB_PATH = os.path.join(TEST_DB_DIR, "test_db.json")
    os.makedirs(TEST_DB_DIR, exist_ok=True)
    # Create a dummy DB entry to simulate recognition
    dummy_embedding = list(np.random.rand(128))
    with open(TEST_DB_PATH, 'w') as f:
        json.dump(
            {"Known_Person_ID": [dummy_embedding]}, f)

    class DummyFaceRecognizer:
        def __init__(self, db_path): self.db_path = db_path
        def extract_embedding(self, face_crop): return np.random.rand(128)

        def recognize_face(self, emb):
            # Simple logic: if embedding is close to 0.5 mean, recognize as known
            if 0.4 < np.mean(emb) < 0.6:
                return "Known_Person_ID", 0.3  # Simulate match
            else:
                return FACE_ID_UNAUTHORIZED, 0.7  # Simulate no match

        def add_face_to_database(self, id, img): pass
        def remove_face_from_database(self, id): pass

    # --- Initialize ---
    try:
        print("--- Initializing Dummy Modules ---")
        detector = DummyFaceDetector()
        recognizer = DummyFaceRecognizer(db_path=TEST_DB_PATH)
        id_associator = IdAssociationModule(
            face_detector=detector, face_recognizer=recognizer,
            metadata_path=None  # Test without metadata first
        )
        print("IdAssociationModule initialized.")

        # --- Create Dummy Frame and Track Detections ---
        img_h, img_w = 480, 640
        frame = np.random.randint(0, 255, (img_h, img_w, 3), dtype=np.uint8)
        # Simulate a tracked person in the top-left, overlapping with the dummy detected face
        track_box = np.array([[5, 5, img_w//2, img_h//2]])
        track_id = np.array([101])
        tracked_detections = sv.Detections(xyxy=track_box)
        tracked_detections.tracker_id = track_id

        # --- Process Frame ---
        print("\n--- Processing Frame --- ")
        updated_detections = id_associator.process_frame(
            frame, tracked_detections)

        # --- Check Results ---
        print("\n--- Results ---")
        if len(updated_detections) > 0:
            print(f"Track ID: {updated_detections.tracker_id[0]}")
            print(f"Assigned Face ID: {updated_detections.data['face_id'][0]}")
            print(
                f"Face Confidence: {updated_detections.data['face_confidence'][0]}")
            print(
                f"Detected Face Box: {updated_detections.data['face_box'][0]}")
        else:
            print("No detections returned after processing.")

        # --- Process another frame where face is not detected ---
        print("\n--- Processing Frame (No Face Detected) --- ")
        frame_no_face = np.zeros(
            (img_h, img_w, 3), dtype=np.uint8)  # Black frame
        # Assume tracker still tracks the box
        tracked_detections_no_face = sv.Detections(xyxy=track_box)
        tracked_detections_no_face.tracker_id = track_id
        updated_detections_no_face = id_associator.process_frame(
            frame_no_face, tracked_detections_no_face)

        print("\n--- Results (No Face Detected) ---")
        if len(updated_detections_no_face) > 0:
            print(f"Track ID: {updated_detections_no_face.tracker_id[0]}")
            print(
                f"Assigned Face ID (should be stale): {updated_detections_no_face.data['face_id'][0]}")
            print(
                f"Face Confidence: {updated_detections_no_face.data['face_confidence'][0]}")
            print(
                f"Detected Face Box: {updated_detections_no_face.data['face_box'][0]}")
        else:
            print("No detections returned.")

    except Exception as e:
        import traceback
        print(f"An unexpected error occurred: {e}")
        traceback.print_exc()
    finally:
        print("\n--- ID Association Example Finished ---")
        # Clean up test directories
        if os.path.exists(TEST_IMG_DIR):
            shutil.rmtree(TEST_IMG_DIR)
        if os.path.exists(TEST_DB_DIR):
            shutil.rmtree(TEST_DB_DIR)
        print("Cleaned up test directories.")
