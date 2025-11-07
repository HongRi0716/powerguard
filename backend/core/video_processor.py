# Video processing module
import cv2
import time
import logging
from threading import Thread

# Configure basic logging
logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s - %(levelname)s - %(message)s')


class VideoProcessor:
    """Handles video input from various sources and basic frame processing."""

    def __init__(self, source, buffer_size=1, resize_dim=None, fps_limit=None):
        """
        Initializes the video processor.

        Args:
            source (str | int): Path to video file, RTSP stream URL, or camera index (e.g., 0).
            buffer_size (int): Size of the frame buffer (not fully implemented yet).
            resize_dim (tuple | None): Target dimensions (width, height) to resize frames. None means no resize.
            fps_limit (int | None): Limit the frame processing rate. None means no limit.
        """
        self.source = source
        self.buffer_size = buffer_size  # Placeholder for future buffering logic
        self.resize_dim = resize_dim
        self.fps_limit = fps_limit
        self.cap = None
        self._last_frame_time = 0
        self._frame_delay = 1.0 / fps_limit if fps_limit else 0

        self._initialize_capture()

    def _initialize_capture(self):
        """Initializes the OpenCV video capture object."""
        try:
            # Attempt to convert source to int for webcam index, otherwise treat as string
            source_param = int(self.source)
        except ValueError:
            source_param = self.source

        logging.info(f"Initializing video capture from: {source_param}")
        self.cap = cv2.VideoCapture(source_param)

        if not self.cap.isOpened():
            logging.error(f"Error: Could not open video source: {self.source}")
            raise IOError(f"Could not open video source: {self.source}")

        # Read one frame to get properties like width, height, fps
        ret, frame = self.cap.read()
        if ret:
            self.width = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            self.height = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            self.fps = self.cap.get(cv2.CAP_PROP_FPS)
            logging.info(
                f"Video source opened successfully. Resolution: {self.width}x{self.height}, FPS: {self.fps:.2f}")
            # Put the first frame back if needed, or handle differently
            # For now, we assume we can just read again for the first 'real' frame
            # Reset position for file sources
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
        else:
            logging.warning(
                "Could not read the first frame to get properties.")
            self.width = None
            self.height = None
            self.fps = None

    def read_frame(self):
        """Reads the next frame from the source, applies preprocessing, and handles FPS limit. Returns frame, timestamp, frame_number."""
        if not self.cap or not self.cap.isOpened():
            logging.warning("Video capture is not initialized or open.")
            return None, None, -1  # Return None for frame, timestamp, and frame_number

        # --- FPS Limiting ---
        if self.fps_limit:
            current_time = time.time()
            time_since_last = current_time - self._last_frame_time
            if time_since_last < self._frame_delay:
                sleep_time = self._frame_delay - time_since_last
                time.sleep(sleep_time)
            self._last_frame_time = time.time()  # Use actual time after potential sleep
        else:
            self._last_frame_time = time.time()

        # --- Read Frame ---
        ret, frame = self.cap.read()

        if not ret:
            logging.info("End of video stream or cannot read frame.")
            self.release()  # Automatically release when stream ends
            return None, None, -1

        # --- Preprocessing ---
        # 1. Resize (if specified)
        if self.resize_dim and (frame.shape[1], frame.shape[0]) != self.resize_dim:
            frame = cv2.resize(frame, self.resize_dim,
                               interpolation=cv2.INTER_AREA)

        # 2. Normalization (Example - can be added if needed by models)
        # frame = frame / 255.0

        # 3. Color Conversion (Example - often needed BGR -> RGB)
        # frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

        # Get current frame number
        frame_number = int(self.cap.get(cv2.CAP_PROP_POS_FRAMES))

        # Timestamp (using the time after reading the frame)
        timestamp = self._last_frame_time

        return frame, timestamp, frame_number

    def release(self):
        """Releases the video capture object."""
        if self.cap and self.cap.isOpened():
            logging.info("Releasing video capture object.")
            self.cap.release()
        self.cap = None

    def is_opened(self):
        """Check if the video capture is opened."""
        return self.cap is not None and self.cap.isOpened()

    def __del__(self):
        """Ensure release is called when the object is destroyed."""
        self.release()


# Example Usage (can be run directly for testing)
if __name__ == '__main__':
    # Test with webcam (index 0)
    # processor = VideoProcessor(source=0, resize_dim=(640, 480), fps_limit=15)

    # Test with a video file (replace with your video path)
    try:
        # Create a dummy video file for testing if none exists
        dummy_file = 'dummy_test_video.mp4'
        # Check if file exists and can be opened before trying to create
        cap_test = cv2.VideoCapture(dummy_file)
        create_dummy = not cap_test.isOpened()
        cap_test.release()

        if create_dummy:
            print(f"Creating dummy video file: {dummy_file}")
            fourcc = cv2.VideoWriter_fourcc(*'mp4v')
            out = cv2.VideoWriter(dummy_file, fourcc, 20.0, (100, 100))
            if not out.isOpened():
                raise IOError(f"Could not open video writer for {dummy_file}")
            for i in range(60):  # 3 seconds of video
                # Create a simple frame with text
                img = cv2.UMat(100, 100, cv2.CV_8UC3,
                               (0, 0, 0))  # Black background
                cv2.putText(
                    img, f'{i}', (10, 70), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
                out.write(img.get())  # Get NumPy array from UMat
            out.release()
            print("Dummy video created.")
        else:
            print(f"Using existing file: {dummy_file}")

        processor = VideoProcessor(source=dummy_file, resize_dim=(320, 240))

        start_time = time.time()
        frame_count = 0

        while processor.is_opened():
            frame, timestamp, frame_num = processor.read_frame()
            if frame is None:
                break

            frame_count += 1
            # Display the resulting frame (optional)
            cv2.imshow('Video Test', frame)

            # Press Q on keyboard to exit
            if cv2.waitKey(1) & 0xFF == ord('q'):
                break

        end_time = time.time()
        duration = end_time - start_time
        avg_fps = frame_count / duration if duration > 0 else 0
        print(
            f"Processed {frame_count} frames in {duration:.2f} seconds (Avg FPS: {avg_fps:.2f})")

    except IOError as e:
        print(f"IOError: {e}")
    except Exception as e:
        import traceback
        print(f"An unexpected error occurred: {e}")
        traceback.print_exc()
    finally:
        # Ensure processor is released if it was created
        if 'processor' in locals() and processor:
            processor.release()
        cv2.destroyAllWindows()
        # Clean up dummy file (optional - keep for next run?)
        # import os
        # if create_dummy and os.path.exists(dummy_file):
        #     try:
        #         os.remove(dummy_file)
        #         print(f"Cleaned up dummy file: {dummy_file}")
        #     except Exception as e:
        #         print(f"Could not remove dummy file: {e}")
