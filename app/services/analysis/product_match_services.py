import uuid
from typing import List, Dict, Any, Optional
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


# Pemetaan kategori bebas → target kategori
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
    """Support Pydantic v2 (model_dump) dan fallback objek biasa."""
    if hasattr(obj, "model_dump"):
        return obj.model_dump()
    out: Dict[str, Any] = {}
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


def _normalize_category(raw: Optional[str]) -> str:
    if not raw:
        return ""
    raw = raw.strip().lower()
    return CATEGORY_MAP.get(raw, raw)


def _ensure_hex(hash_or_plain: str) -> Optional[str]:
    """Normalize hex: tambah '#' kalau hilang, validasi panjang 3/6, uppercase."""
    if not hash_or_plain:
        return None
    s = hash_or_plain.strip()
    if not s.startswith("#"):
        s = "#" + s
    # buang spasi / CRLF
    s = s.replace(" ", "")
    # valid length (#RGB atau #RRGGBB)
    if len(s) not in (4, 7):
        return None
    return s.upper()


def _color_match_score(best_delta_e: Optional[float]) -> float:
    """ΔE → 0..100 (semakin kecil ΔE, semakin besar skor)."""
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
            logger.warning("[Recs] Analysis result not found.")
            return {"hijab": [], "clothes": []}

        logger.info(
            "[Recs] AnalysisResult: id={}, face_shape_id={}, body_shape_id={}, bmi_category_id={}",
            getattr(analysis_result, "id", None),
            getattr(analysis_result, "face_shape_id", None),
            getattr(analysis_result, "body_shape_id", None),
            getattr(analysis_result, "bmi_category_id", None),
        )

        # Ambil palet warna rekomendasi (LAB)
        recommended_lab: List[list[float]] = []
        color_analysis = self.color_analysis_repo.get_by_id(analysis_result.color_analysis_id)
        if color_analysis and getattr(color_analysis, "best_colour", None):
            logger.info(f"[Recs] Best colours: {color_analysis.best_colour}")
            for hex_code in color_analysis.best_colour:
                try:
                    hex_norm = _ensure_hex(hex_code)
                    if not hex_norm:
                        logger.warning(f"[Recs] Skip invalid HEX from best_colour: {hex_code}")
                        continue
                    lab = color_utils.rgb_to_lab(color_utils.hex_to_rgb(hex_norm))
                    recommended_lab.append(lab)
                except Exception as e:
                    logger.error(f"[Recs] Failed convert best_colour {hex_code} -> LAB: {e}")
            logger.info(f"[Recs] Processed {len(recommended_lab)} LAB colours from palette")
        else:
            logger.warning("[Recs] No best_colour palette found; color scoring will be 0")

        # Load data master & compat
        products = self.product_repo.get_all()
        product_colors = self.product_color_repo.get_all()
        face_compat = self.face_shape_compat_repo.get_all()
        body_compat = self.body_shape_compat_repo.get_all()
        bmi_compat = self.bmi_compat_repo.get_all()
        logger.info(
            "[Recs] Loaded: products={}, product_colors={}, face={}, body={}, bmi={}",
            len(products), len(product_colors), len(face_compat), len(body_compat), len(bmi_compat)
        )

        # Index cepat
        face_scores = {(i.product_id, i.face_shape_id): i.compatibility_score for i in face_compat}
        body_scores = {(i.product_id, i.body_shape_id): i.compatibility_score for i in body_compat}
        bmi_scores  = {(i.product_id, i.bmi_category_id): i.compatibility_score for i in bmi_compat}

        colors_by_product = defaultdict(list)
        for c in product_colors:
            if getattr(c, "is_available", True):
                colors_by_product[c.product_id].append(c)

        ranked_hijab: List[Dict[str, Any]] = []
        ranked_clothes: List[Dict[str, Any]] = []

        for p in products:
            try:
                pdata = _safe_dump(p)
                raw_cat = pdata.get("category") or getattr(p, "category", "")
                category = _normalize_category(raw_cat)

                # ===== Hitung Color =====
                available_colors = colors_by_product.get(p.id, [])
                distances: List[Dict[str, float]] = []
                best_delta: Optional[float] = None
                reasons: List[str] = []

                if not available_colors:
                    reasons.append("No available product colors for this item.")
                    logger.debug("[Recs] product={} has no available colors", getattr(p, "id", None))

                if recommended_lab and available_colors:
                    for pc in available_colors:
                        try:
                            hex_norm = _ensure_hex(pc.hex_color)
                            if not hex_norm:
                                reasons.append(f"Invalid product HEX '{pc.hex_color}' skipped.")
                                logger.debug("[Recs] product={} invalid HEX color='{}'", p.id, pc.hex_color)
                                continue
                            plab = color_utils.rgb_to_lab(color_utils.hex_to_rgb(hex_norm))
                            mind = min(color_utils.calculate_delta_e(plab, rec) for rec in recommended_lab)
                            distances.append({"hex": hex_norm, "distance": mind})
                            best_delta = mind if best_delta is None else min(best_delta, mind)
                        except Exception as e:
                            reasons.append(f"Error computing ΔE for '{getattr(pc,'hex_color',None)}': {e}")
                            logger.error("[Recs] product={} color='{}' ΔE error: {}", p.id, getattr(pc,'hex_color',None), e)

                distances.sort(key=lambda x: x["distance"])
                top_hexes = [d["hex"] for d in distances[:5]]
                color_score = _color_match_score(best_delta)

                # ===== Hitung Compatibility =====
                face_val = body_val = bmi_val = 0.0
                if category == "hijab":
                    face_val = float(face_scores.get((p.id, analysis_result.face_shape_id), 0) or 0)
                    if face_val == 0:
                        reasons.append("No face-shape compatibility row found for this product.")
                elif category == "clothes":
                    body_val = float(body_scores.get((p.id, analysis_result.body_shape_id), 0) or 0)
                    bmi_val  = float(bmi_scores.get((p.id, analysis_result.bmi_category_id), 0) or 0)
                    if body_val == 0:
                        reasons.append("No body-shape compatibility row found for this product.")
                    if bmi_val == 0:
                        reasons.append("No BMI compatibility row found for this product.")

                # ===== Gabung Skor =====
                if category == "hijab":
                    total = 0.7 * face_val + 0.3 * color_score
                elif category == "clothes":
                    compat_sum = body_val + bmi_val
                    total = 0.5 * compat_sum + 0.5 * color_score
                else:
                    # selain 2 kategori itu, skip
                    logger.debug("[Recs] product={} skipped category raw='{}' normalized='{}'", p.id, raw_cat, category)
                    continue

                # Inject hasil per-produk
                pdata["color_recommendations"] = top_hexes
                pdata["score_breakdown"] = {
                    "face": face_val if category == "hijab" else None,
                    "body": body_val if category == "clothes" else None,
                    "bmi":  bmi_val  if category == "clothes" else None,
                    "color": round(color_score, 2) if (recommended_lab and available_colors) else 0.0,
                    "reasons": reasons,  # supaya kamu tahu kenapa 0
                }
                pdata["total_score"] = round(float(total), 2)

                logger.debug(
                    "[Recs] product={} cat={} score(face={}, body={}, bmi={}, color={}) total={} top_colors={}",
                    getattr(p, "id", None),
                    category,
                    pdata["score_breakdown"]["face"],
                    pdata["score_breakdown"]["body"],
                    pdata["score_breakdown"]["bmi"],
                    pdata["score_breakdown"]["color"],
                    pdata["total_score"],
                    top_hexes,
                )

                if category == "hijab":
                    ranked_hijab.append(pdata)
                else:
                    ranked_clothes.append(pdata)

            except Exception as e:
                logger.exception(f"[Recs] Unexpected error processing product id={getattr(p, 'id', None)}: {e}")

        ranked_hijab.sort(key=lambda x: x["total_score"], reverse=True)
        ranked_clothes.sort(key=lambda x: x["total_score"], reverse=True)

        logger.info("[Recs] Final counts -> hijab={} clothes={}", len(ranked_hijab), len(ranked_clothes))
        return {
            "hijab": ranked_hijab[:3],
            "clothes": ranked_clothes[:3],
        }
