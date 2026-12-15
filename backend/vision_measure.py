import math
import os
import cv2
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision

DEFAULT_MODEL_PATH = os.path.join(
    os.path.dirname(__file__), "..", "models", "pose_landmarker_heavy.task"
)


def ellipse_circumference_cm(width_cm: float, depth_cm: float) -> float:
    """Ramanujan's approximation for the perimeter of an ellipse with diameters width_cm and depth_cm."""
    a = max(width_cm, 0.1) / 2.0
    b = max(depth_cm, 0.1) / 2.0
    h = ((a - b) ** 2) / ((a + b) ** 2)
    return round(
        math.pi * (a + b) * (1.0 + (3.0 * h) / (10.0 + math.sqrt(max(0.0, 4.0 - 3.0 * h)))),
        1,
    )


class BodyMeasurementEstimator:
    def __init__(self, model_path: str = DEFAULT_MODEL_PATH):
        if not os.path.exists(model_path):
            raise FileNotFoundError(
                f"Pose landmarker model not found at '{model_path}'. "
                "Download pose_landmarker_heavy.task into models/ first."
            )
        base_options = python.BaseOptions(model_asset_path=model_path)
        options = vision.PoseLandmarkerOptions(
            base_options=base_options,
            running_mode=vision.RunningMode.IMAGE,
            num_poses=1,
            min_pose_detection_confidence=0.5,
            min_pose_presence_confidence=0.5,
        )
        self.landmarker = vision.PoseLandmarker.create_from_options(options)

    def close(self):
        self.landmarker.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

    def _extract_keypoints_px(
        self, image_path: str
    ) -> tuple[dict[int, tuple[float, float, float]], int, int]:
        bgr = cv2.imread(image_path)
        if bgr is None:
            raise ValueError(f"Could not read image at '{image_path}'")

        height_px, width_px, _ = bgr.shape
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        result = self.landmarker.detect(mp_image)

        if not result.pose_landmarks:
            raise ValueError(
                f"No human pose detected in '{image_path}'. Ensure full body is clearly visible."
            )

        landmarks = result.pose_landmarks[0]
        keypoints: dict[int, tuple[float, float, float]] = {}
        for idx, lm in enumerate(landmarks):
            visibility = float(lm.visibility) if lm.visibility is not None else 1.0
            keypoints[idx] = (lm.x * width_px, lm.y * height_px, visibility)

        return keypoints, width_px, height_px

    @staticmethod
    def _estimate_scale_cm_per_px(
        keypoints: dict[int, tuple[float, float, float]], actual_height_cm: float
    ) -> float:
        """
        Approximates full body height from nose (0) to ankle midpoint (27, 28)
        plus a crown-to-sole allowance.
        """
        nose_y = keypoints[0][1]
        left_ankle_y = keypoints[27][1]
        right_ankle_y = keypoints[28][1]
        ankle_y = (left_ankle_y + right_ankle_y) / 2.0

        span_px = abs(ankle_y - nose_y) * 1.08
        if span_px < 20.0:
            raise ValueError("Detected body span is too small; upload a full-body photo.")
        return actual_height_cm / span_px

    @staticmethod
    def _midpoint(
        p1: tuple[float, float, float], p2: tuple[float, float, float]
    ) -> tuple[float, float]:
        return ((p1[0] + p2[0]) / 2.0, (p1[1] + p2[1]) / 2.0)

    def estimate_fit_profile(
        self,
        front_image_path: str,
        actual_height_cm: float,
        side_image_path: str | None = None,
    ) -> dict:
        if actual_height_cm < 100 or actual_height_cm > 250:
            raise ValueError("actual_height_cm must be between 100 and 250 cm.")

        front_kps, _, _ = self._extract_keypoints_px(front_image_path)
        scale = self._estimate_scale_cm_per_px(front_kps, actual_height_cm)

        # Approximate outer silhouette widths from pose joint landmarks (tune against tape measure)
        shoulder_width_cm = abs(front_kps[12][0] - front_kps[11][0]) * scale * 1.15
        hip_width_cm = abs(front_kps[24][0] - front_kps[23][0]) * scale * 1.65

        chest_width_cm = shoulder_width_cm * 0.92
        waist_width_cm = max(shoulder_width_cm * 0.76, hip_width_cm * 0.78)

        if side_image_path and os.path.exists(side_image_path):
            side_kps, _, _ = self._extract_keypoints_px(side_image_path)
            side_scale = self._estimate_scale_cm_per_px(side_kps, actual_height_cm)
            side_shoulder = self._midpoint(side_kps[11], side_kps[12])
            side_hip = self._midpoint(side_kps[23], side_kps[24])
            torso_span_px = max(abs(side_shoulder[0] - side_hip[0]) * 0.65, 10.0)
            depth_cm = torso_span_px * side_scale
            chest_depth_cm = depth_cm * 1.05
            waist_depth_cm = depth_cm * 0.92
            hip_depth_cm = depth_cm * 1.02
            measurement_mode = "front_and_side"
        else:
            chest_depth_cm = chest_width_cm * 0.78
            waist_depth_cm = waist_width_cm * 0.76
            hip_depth_cm = hip_width_cm * 0.80
            measurement_mode = "front_only_estimated"

        chest_cm = round(ellipse_circumference_cm(chest_width_cm, chest_depth_cm) * 1.04, 1)
        waist_cm = round(ellipse_circumference_cm(waist_width_cm, waist_depth_cm) * 1.03, 1)
        hip_cm = round(ellipse_circumference_cm(hip_width_cm, hip_depth_cm) * 1.05, 1)
        shoulder_cm = round(shoulder_width_cm * 1.03, 1)

        return {
            "height_cm": actual_height_cm,
            "mode": measurement_mode,
            "measurements_cm": {
                "chest": chest_cm,
                "waist": waist_cm,
                "hip": hip_cm,
                "shoulder_width": shoulder_cm,
            },
            "notes": [
                "Initial geometric estimate from pose landmarks; calibrate against real tape measurements for bespoke tailoring."
            ],
        }


if __name__ == "__main__":
    import json
    import sys

    if len(sys.argv) < 3:
        print("Usage: python backend/vision_measure.py <front_photo_path> <height_cm> [side_photo_path]")
        sys.exit(1)

    front_img = sys.argv[1]
    height_val = float(sys.argv[2])
    side_img = sys.argv[3] if len(sys.argv) > 3 else None

    with BodyMeasurementEstimator() as estimator:
        profile = estimator.estimate_fit_profile(front_img, height_val, side_img)
        print(json.dumps(profile, indent=2))
