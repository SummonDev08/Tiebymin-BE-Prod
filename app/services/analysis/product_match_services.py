# app/services/analysis/product_match_services.py
import uuid
from typing import List, Dict, Any
from collections import defaultdict

from loguru import logger
from app.utils import color_utils

from app.repositories.user_analysis_result_repository import UserAnalysisResultRepository
from app.repositories.product_repository import ProductRepository
from app.repositories.product_color_repository import ProductColorRepository
from app.repositories.color_analysis_repository import ColorAnalysisRepository
from app.repositories.product_face_shape_compatibility_repository import ProductFaceShapeCompatibilityRepository
from app.repositories.product_body_shape_compatibility_repository import ProductBodyShapeCompatibilityRepository
from app.repositories.product_bmi_compatibility_repository import ProductBmiCompatibilityRepository


# Normalisasi kategori agar data yang datang seperti "Tops", "Shawl", "Outerwear" tetap bisa dipetakan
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
    """Aman untuk Pydantic v2 (model_dump) dan fallback kalau object bukan Pydantic."""
    if hasattr(obj, "model_dump"):
        return obj.model_dump()
    out = {}
    for k in dir(obj):
        if k.startswith("_"):
            continue
        try:
            v = getattr(obj, k)
        except Exception:
            continue
        if callable(v):
            continue
        out[k] = v
    return out


def _normalize_category(raw: str) -> str:
    if not raw:
        return ""
    raw = raw.strip().lower()
    return CATEGORY_MAP.get(raw, raw)


def _color_match_score(best_delta_e: float | None) -> float:
    """
    Map ΔE (≈0–100) ke skor 0–100 (semakin kecil ΔE → skor makin tinggi).
    """
    if best_delta_e is None:
        return 0.0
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
        bmi_compat_repo: ProductBmiCompatibilityRepository,
    ):
        self.user_analysis_repo = user_analysis_repo
        self.product_repo = product_repo
        self.product_color_repo = product_color_repo
        self.color_analysis_repo = color_analysis_repo
        self.face_shape_compat_repo = face_shape_compat_repo
        self.body_shape_compat_repo = body_shape_compat_repo
        self.bmi_compat_repo = bmi_compat_repo

    def get_recommendations(self, analysis_result_id: uuid.UUID) -> Dict[str, List[Dict[str, Any]]]:
        logger.info(f"[Recs] Start get_recommendations analysis_result_id={analysis_result_id}")

        analysis_result = self.user_analysis_repo.get_by_id(analysis_result_id)
        if not analysis_result:
            logger.warning("[Recs] Analysis result not found")
            return {"hijab": [], "clothes": []}
        logger.info(f"[Recs] Found analysis_result id={analysis_result.id} face_shape_id={getattr(analysis_result, 'face_shape_id', None)} body_shape_id={getattr(analysis_result, 'body_shape_id', None)} bmi_category_id={getattr(analysis_result, 'bmi_category_id', None)}")

        # Palette dari color analysis
        color_analysis = self.color_analysis_repo.get_by_id(analysis_result.color_analysis_id)
        logger.info(f"[Recs] Color analysis: {getattr(color_analysis, 'id', None)}")
        recommended_lab: List[list[float]] = []
        if color_analysis and getattr(color_analysis, "best_colour", None):
            logger.info(f"[Recs] Best colours: {color_analysis.best_colour}")
            for hex_code in color_analysis.best_colour:
                try:
                    lab = color_utils.rgb_to_lab(color_utils.hex_to_rgb(hex_code))
                    recommended_lab.append(lab)
                except Exception as e:
                    logger.error(f"[Recs] Failed convert hex->LAB for {hex_code}: {e}")
            logger.info(f"[Recs] Processed {len(recommended_lab)} recommended LAB colors")

        # Load data master & compat
        products = self.product_repo.get_all()
        product_colors = self.product_color_repo.get_all()
        face_compat = self.face_shape_compat_repo.get_all()
        body_compat = self.body_shape_compat_repo.get_all()
        bmi_compat = self.bmi_compat_repo.get_all()
        logger.info(f"[Recs] Loaded: {len(products)} products, {len(product_colors)} product_colors, face={len(face_compat)}, body={len(body_compat)}, bmi={len(bmi_compat)}")

        # Index cepat
        face_scores = {(i.product_id, i.face_shape_id): i.compatibility_score for i in face_compat}
        body_scores = {(i.product_id, i.body_shape_id): i.compatibility_score for i in body_compat}
        bmi_scores  = {(i.product_id, i.bmi_category_id): i.compatibility_score for i in bmi_compat}

        colors_by_product = defaultdict(list)
        for c in product_colors:
            colors_by_product[c.product_id].append(c)

        ranked_hijab: List[Dict[str, Any]] = []
        ranked_clothes: List[Dict[str, Any]] = []

        for p in products:
            try:
                pdata = _safe_dump(p)
                raw_cat = pdata.get("category") or getattr(p, "category", "")
                category = _normalize_category(raw_cat)

                # Hitung kecocokan warna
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
                        except Exception as e:
                            logger.error(f"[Recs] product={p.id} color={pc.hex_color} delta_e error: {e}")

                distances.sort(key=lambda x: x["distance"])
                top_hexes = [d["hex"] for d in distances[:5]]
                color_score = _color_match_score(best_delta)

                pdata["color_recommendations"] = top_hexes
                pdata["color_match_score"] = round(color_score, 2)

                # Skor akhir per kategori
                if category == "hijab":
                    face = float(face_scores.get((p.id, analysis_result.face_shape_id), 0) or 0)
                    total = 0.7 * face + 0.3 * color_score
                    pdata["total_compatibility_score"] = round(total, 2)
                    if top_hexes or total > 0:
                        ranked_hijab.append(pdata)
                    logger.debug(f"[Recs] product={p.id} name={pdata.get('name')} cat=hijab face={face} color={color_score:.2f} total={total:.2f} top_colors={top_hexes}")

                elif category == "clothes":
                    body = float(body_scores.get((p.id, analysis_result.body_shape_id), 0) or 0)
                    bmi  = float(bmi_scores.get((p.id, analysis_result.bmi_category_id), 0) or 0)
                    compat = body + bmi
                    total = 0.5 * compat + 0.5 * color_score
                    pdata["total_compatibility_score"] = round(total, 2)
                    if top_hexes or total > 0:
                        ranked_clothes.append(pdata)
                    logger.debug(f"[Recs] product={p.id} name={pdata.get('name')} cat=clothes body={body} bmi={bmi} color={color_score:.2f} total={total:.2f} top_colors={top_hexes}")
                else:
                    # Kategori lain di-skip, tapi tetap kita log supaya kelihatan
                    logger.debug(f"[Recs] product={p.id} name={pdata.get('name')} skipped category={raw_cat} -> normalized={category}")

            except Exception as e:
                logger.exception(f"[Recs] Unexpected error processing product id={getattr(p, 'id', None)}: {e}")

        ranked_hijab.sort(key=lambda x: x["total_compatibility_score"], reverse=True)
        ranked_clothes.sort(key=lambda x: x["total_compatibility_score"], reverse=True)

        logger.info(f"[Recs] Final results -> hijab={len(ranked_hijab)} clothes={len(ranked_clothes)}")
        result = {
            "hijab": ranked_hijab[:3],
            "clothes": ranked_clothes[:3],
        }
        logger.info(f"[Recs] Returning recommendations: hijab={len(result['hijab'])} clothes={len(result['clothes'])}")
        return result
