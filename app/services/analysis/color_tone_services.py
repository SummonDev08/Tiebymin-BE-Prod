import numpy as np
from PIL import Image
import io
import cv2
import mediapipe as mp
import math
from typing import Dict, Any


class ColorToneService:
    def __init__(self):
        # Detail Palette
        self.SKIN_PALETTE = {
            "Winter Clear": (223, 189, 160), "Winter Cool": (211, 170, 150), "Winter Deep": (218, 153, 120),
            "Summer Soft": (228, 183, 162), "Summer Light": (209, 170, 138), "Summer Cool": (211, 163, 153),
            "Spring Warm": (229, 181, 147), "Spring Light": (215, 163, 133), "Spring Clear": (206, 159, 145),
            "Autumn Warm": (173, 114, 85), "Autumn Soft": (226, 160, 117), "Autumn Deep": (141, 92, 68),
        }
        self.EYE_PALETTE = {
            "Winter Clear": (90, 97, 97), "Winter Cool": (93, 81, 73), "Winter Deep": (53, 38, 28),
            "Summer Soft": (127, 113, 107), "Summer Light": (96, 102, 105), "Summer Cool": (77, 87, 87),
            "Spring Warm": (113, 119, 119), "Spring Light": (121, 116, 101), "Spring Clear": (79, 79, 74),
            "Autumn Warm": (77, 49, 39), "Autumn Soft": (77, 58, 47), "Autumn Deep": (42, 32, 26),
        }
        self.SEASON_MAP = {
            "Winter Clear": "True Winter", "Winter Cool": "Cool Winter", "Winter Deep": "Deep Winter",
            "Summer Soft": "Soft Summer", "Summer Light": "Light Summer", "Summer Cool": "True Summer",
            "Spring Warm": "Warm Spring", "Spring Light": "Light Spring", "Spring Clear": "True Spring",
            "Autumn Warm": "True Autumn", "Autumn Soft": "Soft Autumn", "Autumn Deep": "Deep Autumn",
        }

    def _calculate_distance(self, rgb1, rgb2, scale_factor=0.5):
        dist = math.sqrt(sum((a - b) ** 2 for a, b in zip(rgb1, rgb2)))
        return dist ** scale_factor

    def _extract_colors_from_landmarks(self, image_rgb: np.ndarray) -> tuple:
        mp_face_mesh = mp.solutions.face_mesh
        face_mesh = mp_face_mesh.FaceMesh(
            static_image_mode=True, max_num_faces=1, refine_landmarks=True, min_detection_confidence=0.5
        )
        results = face_mesh.process(image_rgb)
        face_mesh.close()

        if not results.multi_face_landmarks:
            raise ValueError("Wajah tidak terdeteksi dalam gambar.")

        face_landmarks = results.multi_face_landmarks[0]
        image_shape = image_rgb.shape

        cheek_indices = [117, 123, 187, 205, 36, 101, 118, 347, 330, 266, 425, 411, 352, 346]
        iris_indices = [469, 470, 471, 472, 474, 475, 476, 477]

        cheek_points = np.array([
            [int(face_landmarks.landmark[i].x * image_shape[1]), int(face_landmarks.landmark[i].y * image_shape[0])]
            for i in cheek_indices
        ])

        iris_points = np.array([
            [int(face_landmarks.landmark[i].x * image_shape[1]), int(face_landmarks.landmark[i].y * image_shape[0])]
            for i in iris_indices
        ])

        mask = np.zeros(image_shape[:2], dtype=np.uint8)
        cv2.fillPoly(mask, [cheek_points], 255)
        mean_skin_color = cv2.mean(image_rgb, mask=mask)
        skin_rgb = (int(mean_skin_color[2]), int(mean_skin_color[1]), int(mean_skin_color[0]))

        mask.fill(0)
        cv2.fillPoly(mask, [iris_points], 255)
        mean_eye_color = cv2.mean(image_rgb, mask=mask)
        eye_rgb = (int(mean_eye_color[2]), int(mean_eye_color[1]), int(mean_eye_color[0]))

        return skin_rgb, eye_rgb

    def detect(self, image_bytes: bytes) -> Dict[str, Any]:
        try:
            image_pil = Image.open(io.BytesIO(image_bytes)).convert('RGB')
            image_rgb = np.array(image_pil)
        except Exception as e:
            raise ValueError(f"Gagal membaca gambar. Error: {e}")

        skin_rgb, eye_rgb = self._extract_colors_from_landmarks(image_rgb)

        if not skin_rgb or not eye_rgb:
            raise ValueError("Tidak dapat mengekstrak warna kulit atau mata.")

        min_combined_distance = float('inf')
        best_season = None
        skin_weight, eye_weight = 0.7, 0.3

        for season, ref_skin_rgb in self.SKIN_PALETTE.items():
            ref_eye_rgb = self.EYE_PALETTE.get(season)
            if not ref_eye_rgb:
                continue

            skin_dist = self._calculate_distance(skin_rgb, ref_skin_rgb)
            eye_dist = self._calculate_distance(eye_rgb, ref_eye_rgb)
            combined_distance = (skin_dist * skin_weight) + (eye_dist * eye_weight)

            if combined_distance < min_combined_distance:
                min_combined_distance = combined_distance
                best_season = season

        final_category = self.SEASON_MAP.get(best_season, "Unknown")

        return {
            "category": final_category,
            "detected_skin_rgb": {"r": skin_rgb[0], "g": skin_rgb[1], "b": skin_rgb[2]},
            "detected_eye_rgb": {"r": eye_rgb[0], "g": eye_rgb[1], "b": eye_rgb[2]}
        }
