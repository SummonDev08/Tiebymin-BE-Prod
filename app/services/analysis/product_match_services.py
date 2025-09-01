# app/services/analysis/product_match_services.py
import uuid
from typing import List, Dict, Any
from collections import defaultdict
from app.utils import color_utils

from app.repositories.user_analysis_result_repository import UserAnalysisResultRepository
from app.repositories.product_repository import ProductRepository
from app.repositories.product_color_repository import ProductColorRepository
from app.repositories.color_analysis_repository import ColorAnalysisRepository
from app.repositories.product_face_shape_compatibility_repository import ProductFaceShapeCompatibilityRepository
from app.repositories.product_body_shape_compatibility_repository import ProductBodyShapeCompatibilityRepository
from app.repositories.product_bmi_compatibility_repository import ProductBmiCompatibilityRepository

CATEGORY_MAP = {
    "hijab": "hijab",
    "shawl": "hijab",
    "scarf": "hijab",
    "pashmina": "hijab",
    "kerudung": "hijab",

    "top": "clothes",
    "tops": "clothes",
    "t-shirt": "clothes",
    "shirt": "clothes",
    "blouse": "clothes",
    "outer": "clothes",
    "outerwear": "clothes",
    "jacket": "clothes",
    "coat": "clothes",
    "dress": "clothes",
    "dresses": "clothes",
    "skirt": "clothes",
    "skirts": "clothes",
    "pants": "clothes",
    "trousers": "clothes",
    "jeans": "clothes",
    "bottoms": "clothes",
    "set": "clothes",
    "co-ord": "clothes",
    "abaya": "clothes",
    "gamis": "clothes",
}

def _safe_dump(obj: Any) -> Dict[str, Any]:
    if hasattr(obj, "model_dump"):
        return obj.model_dump()
    # very light fallback (shouldn’t hit if repos return Pydantic)
    return {k: getattr(obj, k) for k in dir(obj) if not k.startswith("_") and not callable(getattr(obj, k, None))}

def _normalize_category(raw: str) -> str:
    if not raw:
        return ""
    raw = raw.strip().lower()
    return CATEGORY_MAP.get(raw, raw)

def _color_match_score(best_delta_e: float | None) -> float:
    """Map ΔE (≈0–100) to 0–100 score: smaller ΔE → higher score."""
    if best_delta_e is None:
        return 0.0
    # Clamp and invert
    d = max(0.0, min(100.0, float(best_delta_e)))
    return 100.0 - d

class ProductRecommendationService:
    def __init__(
        self,
        user_analysis_repo: UserAnalysisResultRepository,
        product_repo: ProductRepository,
        product_color_repo: ProductColorRepository,
        color_analysis_repo: ColorAnalysisRepository,
        face_shape_compat_repo: ProductFaceShapeCompatibilityRepository,
        body_shape_compat_repo: ProductBodyShapeCompatibilityRepository,
        bmi_compat_repo: ProductBmiCompatibilityRepository
    ):
        self.user_analysis_repo = user_analysis_repo
        self.product_repo = product_repo
        self.product_color_repo = product_color_repo
        self.color_analysis_repo = color_analysis_repo
        self.face_shape_compat_repo = face_shape_compat_repo
        self.body_shape_compat_repo = body_shape_compat_repo
        self.bmi_compat_repo = bmi_compat_repo

    def get_recommendations(self, analysis_result_id: uuid.UUID) -> Dict[str, List[Dict[str, Any]]]:
        analysis_result = self.user_analysis_repo.get_by_id(analysis_result_id)
        if not analysis_result:
            return {"hijab": [], "clothes": []}

        # Build recommended LAB palette
        recommended_lab = []
        color_analysis = self.color_analysis_repo.get_by_id(analysis_result.color_analysis_id)
        if color_analysis and getattr(color_analysis, "best_colour", None):
            for hex_code in color_analysis.best_colour:
                try:
                    lab = color_utils.rgb_to_lab(color_utils.hex_to_rgb(hex_code))
                    recommended_lab.append(lab)
                except Exception:
                    continue

        products = self.product_repo.get_all()
        product_colors = self.product_color_repo.get_all()
        face_compat = self.face_shape_compat_repo.get_all()
        body_compat = self.body_shape_compat_repo.get_all()
        bmi_compat = self.bmi_compat_repo.get_all()

        face_scores = {(i.product_id, i.face_shape_id): i.compatibility_score for i in face_compat}
        body_scores = {(i.product_id, i.body_shape_id): i.compatibility_score for i in body_compat}
        bmi_scores  = {(i.product_id, i.bmi_category_id): i.compatibility_score for i in bmi_compat}

        colors_by_product = defaultdict(list)
        for c in product_colors:
            colors_by_product[c.product_id].append(c)

        ranked_hijab, ranked_clothes = [], []

        for p in products:
            pdata = _safe_dump(p)
            category = _normalize_category(pdata.get("category") or getattr(p, "category", ""))

            # compute best color match ΔE and top-5 hexes
            available_colors = colors_by_product.get(p.id, [])
            distances = []
            best_delta = None
            if recommended_lab and available_colors:
                for pc in available_colors:
                    try:
                        plab = color_utils.rgb_to_lab(color_utils.hex_to_rgb(pc.hex_color))
                        mind = min(color_utils.calculate_delta_e(plab, rec) for rec in recommended_lab)
                        distances.append({"hex": pc.hex_color, "distance": mind})
                        best_delta = mind if best_delta is None else min(best_delta, mind)
                    except Exception:
                        continue

            distances.sort(key=lambda x: x["distance"])
            top_hexes = [d["hex"] for d in distances[:5]]
            color_score = _color_match_score(best_delta)
            pdata["color_recommendations"] = top_hexes
            pdata["color_match_score"] = round(color_score, 2)

            if category == "hijab":
                # weights: 70% face compat, 30% color
                face = face_scores.get((p.id, analysis_result.face_shape_id), 0) or 0
                total = 0.7 * float(face) + 0.3 * color_score
                if top_hexes or total > 0:
                    pdata["total_compatibility_score"] = round(total, 2)
                    ranked_hijab.append(pdata)

            elif category == "clothes":
                # weights: 50% (body+bmi), 50% color
                body = body_scores.get((p.id, analysis_result.body_shape_id), 0) or 0
                bmi  = bmi_scores.get((p.id, analysis_result.bmi_category_id), 0) or 0
                compat = float(body) + float(bmi)
                total = 0.5 * compat + 0.5 * color_score
                if top_hexes or total > 0:
                    pdata["total_compatibility_score"] = round(total, 2)
                    ranked_clothes.append(pdata)

        ranked_hijab.sort(key=lambda x: x["total_compatibility_score"], reverse=True)
        ranked_clothes.sort(key=lambda x: x["total_compatibility_score"], reverse=True)

        return {
            "hijab":   ranked_hijab[:3],
            "clothes": ranked_clothes[:3],
        }
