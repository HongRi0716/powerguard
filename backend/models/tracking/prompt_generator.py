"""
Point Generator module for SAM prompting.

This module provides utilities to generate prompting points for the Segment Anything Model (SAM),
with support for future integration with text-based detection models like GDINO.
"""

import logging
import numpy as np
import cv2


class PointsGenerator:
    """Generate prompting points for SAM model.

    This class can be extended to integrate with GDINO for text-based object detection.
    Currently implements a basic grid-based point generation strategy.
    """

    def __init__(self, frame):
        """Initialize with a video frame.

        Args:
            frame: Video frame to analyze
        """
        self.frame = frame
        self.height, self.width = frame.shape[:2]
        # Store frame properties for point generation
        self.center_x = self.width // 2
        self.center_y = self.height // 2

    def generate(self, max_points=5, text_prompt="person"):
        """Generate points for SAM prompting.

        Args:
            max_points: Maximum number of points to generate
            text_prompt: Class to detect (default: "person") - for future GDINO integration

        Returns:
            points: Array of point coordinates
            point_labels: Array of point labels (1=positive, 0=negative)
        """
        logging.info(
            f"Generating up to {max_points} points for prompt: '{text_prompt}'")

        # TODO: Replace this with GDINO-based detection in future implementation

        # Basic implementation: generate points in strategic locations
        points = []
        point_labels = []

        # Always include center point
        points.append([self.center_x, self.center_y])
        point_labels.append(1)  # Positive sample

        if max_points > 1:
            # Add strategic points in an X pattern if more points requested
            offset = min(self.width, self.height) // 4

            # Top-left
            if len(points) < max_points:
                points.append([self.center_x - offset, self.center_y - offset])
                point_labels.append(1)

            # Top-right
            if len(points) < max_points:
                points.append([self.center_x + offset, self.center_y - offset])
                point_labels.append(1)

            # Bottom-left
            if len(points) < max_points:
                points.append([self.center_x - offset, self.center_y + offset])
                point_labels.append(1)

            # Bottom-right
            if len(points) < max_points:
                points.append([self.center_x + offset, self.center_y + offset])
                point_labels.append(1)

        # Log the generated points
        logging.info(f"Generated {len(points)} points for SAM prompting")

        return np.array(points), np.array(point_labels)

    def _detect_with_gdino(self, text_prompt="person"):
        """Placeholder for future GDINO integration.

        Args:
            text_prompt: Text prompt for GDINO (e.g., "person", "car")

        Returns:
            detections: List of detected objects with bounding boxes
        """
        # TODO: Implement GDINO detection
        logging.warning("GDINO detection not yet implemented")
        return []


def main():
    """Test the PointsGenerator with a sample image."""
    # Create a sample image
    image = np.zeros((480, 640, 3), dtype=np.uint8)

    # Generate points
    generator = PointsGenerator(image)
    points, labels = generator.generate(max_points=5, text_prompt="person")

    # Display points on image
    for i, (point, label) in enumerate(zip(points, labels)):
        color = (0, 255, 0) if label == 1 else (0, 0, 255)
        cv2.circle(image, (int(point[0]), int(point[1])), 5, color, -1)
        cv2.putText(image, f"Point {i}", (int(point[0])+10, int(point[1])),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1)

    # Display image
    cv2.imshow("Points Generator Test", image)
    cv2.waitKey(0)
    cv2.destroyAllWindows()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
