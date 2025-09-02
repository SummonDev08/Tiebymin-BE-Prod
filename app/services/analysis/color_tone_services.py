import numpy as np
from PIL import Image
import io
import cv2
import mediapipe as mp
import math
from typing import Dict, Any


class ColorToneService:
    def __init__(
        self,
        skin_weight: float = 0.7,
        eye_weight: float = 0.3,
        scale_factor: float = 0.5,
        min_detection_confidence: float = 0.5,
    ):
        # === Palettes persis seperti versi awal (UPPERCASE + underscore) ===
        self.SKIN_PALETTE = {
            "WINTER_CLEAR": (223, 189, 160),
            "WINTER_COOL": (211, 170, 150),
            "WINTER_DEEP": (218, 153, 120),
            "SUMMER_SOFT": (228, 183, 162),
            "SUMMER_LIGHT": (209, 170, 138),
            "SUMMER_COOL": (211, 163, 153),
            "SPRING_WARM": (229, 181, 147),
            "SPRING_LIGHT": (215, 163, 133),
            "SPRING_CLEAR": (206, 159, 145),
            "AUTUMN_WARM": (173, 114, 85),
            "AUTUMN_SOFT": (226, 160, 117),
            "AUTUMN_DEEP": (141, 92, 68),
        }
        self.EYE_PALETTE = {
            "WINTER_CLEAR": (90, 97, 97),
            "WINTER_COOL": (93, 81, 73),
            "WINTER_DEEP": (53, 38, 28),
            "SUMMER_SOFT": (127, 113, 107),
            "SUMMER_LIGHT": (96, 102, 105),
            "SUMMER_COOL": (77, 87, 87),
            "SPRING_WARM": (113, 119, 119),
            "SPRING_LIGHT": (121, 116, 101),
            "SPRING_CLEAR": (79, 79, 74),
            "AUTUMN_WARM": (77, 49, 39),
            "AUTUMN_SOFT": (77, 58, 47),
            "AUTUMN_DEEP": (42, 32, 26),
        }

        # Mapping ke label akhir (tetap seperti versi keduamu)
        self.SEASON_MAP = {
            "WINTER_CLEAR": "True Winter",
            "WINTER_COOL": "Cool Winter",
            "WINTER_DEEP": "Deep Winter",
            "SUMMER_SOFT": "Soft Summer",
            "SUMMER_LIGHT": "Light Summer",
            "SUMMER_COOL": "True Summer",
            "SPRING_WARM": "Warm Spring",
            "SPRING_LIGHT": "Light Spring",
            "SPRING_CLEAR": "True Spring",
            "AUTUMN_WARM": "True Autumn",
            "AUTUMN_SOFT": "Soft Autumn",
            "AUTUMN_DEEP": "Deep Autumn",
        }

        # Hyperparameters persis sesuai niat versi awal
        self.skin_weight = skin_weight
        self.eye_weight = eye_weight
        self.scale_factor = scale_factor
        self.min_detection_confidence = min_detection_confidence

    # === Euclidean distance + downscaling seperti kode awal ===
    def _calculate_distance(self, rgb1, rgb2):
        dist = math.sqrt(sum((a - b) ** 2 for a, b in zip(rgb1, rgb2)))
        return dist ** self.scale_factor

    # === Ekstraksi warna: gunakan cheek + iris indices persis pendekatan awal ===
    def _extract_colors_from_landmarks(self, image_rgb: np.ndarray) -> tuple:
        mp_face_mesh = mp.solutions.face_mesh
        face_mesh = mp_face_mesh.FaceMesh(
            static_image_mode=True,
            max_num_faces=1,
            refine_landmarks=True,
            min_detection_confidence=self.min_detection_confidence,
        )
        results = face_mesh.process(image_rgb)
        face_mesh.close()

        if not results.multi_face_landmarks:
            raise ValueError("Wajah tidak terdeteksi dalam gambar.")

        face_landmarks = results.multi_face_landmarks[0]
        h, w = image_rgb.shape[:2]

        # Cheek (gabungan kiri+kanan) & Iris (kiri+kanan) mengikuti indeks versi awal
        left_cheek_indices = [117, 123, 187, 205, 36, 101, 118]
        right_cheek_indices = [347, 330, 266, 425, 411, 352, 346]
        left_eye_indices = [469, 470, 471, 472]
        right_eye_indices = [474, 475, 476, 477]

        def idx_to_points(idxs):
            return np.array(
                [[int(face_landmarks.landmark[i].x * w), int(face_landmarks.landmark[i].y * h)] for i in idxs],
                dtype=np.int32,
            )

        left_cheek_pts = idx_to_points(left_cheek_indices)
        right_cheek_pts = idx_to_points(right_cheek_indices)
        left_eye_pts = idx_to_points(left_eye_indices)
        right_eye_pts = idx_to_points(right_eye_indices)

        # Gunakan BGR untuk cv2.mean agar akurat (lalu konversi ke RGB)
        image_bgr = cv2.cvtColor(image_rgb, cv2.COLOR_RGB2BGR)

        # Skin mask (gabung kedua pipi)
        skin_mask = np.zeros((h, w), dtype=np.uint8)
        if len(left_cheek_pts) > 0:
            cv2.fillPoly(skin_mask, [left_cheek_pts], 255)
        if len(right_cheek_pts) > 0:
            cv2.fillPoly(skin_mask, [right_cheek_pts], 255)
        mean_skin_bgr = cv2.mean(image_bgr, mask=skin_mask)
        skin_rgb = (int(mean_skin_bgr[2]), int(mean_skin_bgr[1]), int(mean_skin_bgr[0]))

        # Eye mask (gabung kedua iris)
        eye_mask = np.zeros((h, w), dtype=np.uint8)
        if len(left_eye_pts) > 0:
            cv2.fillPoly(eye_mask, [left_eye_pts], 255)
        if len(right_eye_pts) > 0:
            cv2.fillPoly(eye_mask, [right_eye_pts], 255)
        mean_eye_bgr = cv2.mean(image_bgr, mask=eye_mask)
        eye_rgb = (int(mean_eye_bgr[2]), int(mean_eye_bgr[1]), int(mean_eye_bgr[0]))

        return skin_rgb, eye_rgb

    # === PUBLIC API (return TIDAK diubah) ===
    def detect(self, image_bytes: bytes) -> Dict[str, Any]:
        try:
            image_pil = Image.open(io.BytesIO(image_bytes)).convert("RGB")
            image_rgb = np.array(image_pil)
        except Exception as e:
            raise ValueError(f"Gagal membaca gambar. Error: {e}")

        skin_rgb, eye_rgb = self._extract_colors_from_landmarks(image_rgb)
        if not skin_rgb or not eye_rgb:
            raise ValueError("Tidak dapat mengekstrak warna kulit atau mata.")

        min_score = float("inf")
        best_key = None

        for key, ref_skin in self.SKIN_PALETTE.items():
            ref_eye = self.EYE_PALETTE.get(key)
            if ref_eye is None:
                continue

            skin_dist = self._calculate_distance(skin_rgb, ref_skin)
            eye_dist = self._calculate_distance(eye_rgb, ref_eye)
            score = (self.skin_weight * skin_dist) + (self.eye_weight * eye_dist)

            if score < min_score:
                min_score = score
                best_key = key

        final_category = self.SEASON_MAP.get(best_key, "Unknown")

        return {
            "category": final_category,
            "detected_skin_rgb": {"r": skin_rgb[0], "g": skin_rgb[1], "b": skin_rgb[2]},
            "detected_eye_rgb": {"r": eye_rgb[0], "g": eye_rgb[1], "b": eye_rgb[2]},
        }


color_tone_service = ColorToneService()
