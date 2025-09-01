import uuid
import math
import logging
from typing import List, Dict, Any, Iterable, Optional
from collections import defaultdict

from app.utils import color_utils

from app.repositories.user_analysis_result_repository import UserAnalysisResultRepository
from app.repositories.product_repository import ProductRepository
from app.repositories.product_color_repository import ProductColorRepository
from app.repositories.color_analysis_repository import ColorAnalysisRepository
from app.repositories.product_face_shape_compatibility_repository import ProductFaceShapeCompatibilityRepository
from app.repositories.product_body_shape_compatibility_repository import ProductBodyShapeCompatibilityRepository
from app.repositories.product_bmi_compatibility_repository import ProductBmiCompatibilityRepository

logger = logging.getLogger(__name__)


# --- Configurable knobs -------------------------------------------------------

# How many items to return per bucket
TOP_K_HIJAB = 5
TOP_K_CLOTHES = 5

# Base weights (will be renormalized if some signals are missing)
WEIGHTS = {
    "hijab": {
        "face": 0.6,
        "color": 0.4,
    },
    "clothes": {
        "body": 0.5,
        "bmi": 0.3,
        "color": 0.2,
    },
}

# Broad category families (lowercased contains match)
HIJAB_KEYWORDS = {"hijab", "kerudung", "pashmina", "shawl", "scarf", "khimar"}
CLOTHES_KEYWORDS = {
    "clothes", "apparel", "garment", "tops", "t-shirt", "shirt", "blouse", "dress",
    "outerwear", "jacket", "coat", "cardigan", "sweater", "hoodie",
    "bottoms", "pants", "trousers", "jeans", "skirt", "shorts", "overall"
}

# A soft cap for ΔE conversion to similarity (ΔE in ~[0..100])
DELTA_E_SIM_MAX = 100.0


# --- Helpers ------------------------------------------------------------------

def _is_hijab_category(cat: Optional[str]) -> bool:
    if not cat:
        return False
    c = cat.strip().lower()
    return any(kw in c for kw in HIJAB_KEYWORDS)


def _is_clothes_category(cat: Optional[str]) -> bool:
    if not cat:
        return False
    c = cat.strip().lower()
    return any(kw in c for kw in CLOTHES_KEYWORDS)


def _safe_model_dump(obj: Any) -> Dict[str, Any]:
    """
    Works with:
    - Pydantic v2 models (has .model_dump())
    - SQLAlchemy ORM instances (fallback attribute walk)
    """
    if hasattr(obj, "model_dump"):
        return obj.model_dump()
    data: Dict[str, Any] = {}
    for k in dir(obj):
        if k.startswith("_"):
            continue
        try:
            v = getattr(obj, k)
        except Exception:
            continue
        if callable(v):
            continue
        # Keep common scalars; complex fields (lists) often are in Pydantic schema already
        if isinstance(v, (str, int, float, bool, type(None), uuid.UUID)):
            data[k] = v
    return data


def _delta_e_to_similarity(min_delta_e: float) -> float:
    """
    Convert ΔE (0 = identical, ~100 = very different) to a [0..100] similarity score.
    """
    if math.isnan(min_delta_e) or min_delta_e is None:
        return 0.0
    # Clamp ΔE to [0..DELTA_E_SIM_MAX] then invert
    de = max(0.0, min(min_delta_e, DELTA_E_SIM_MAX))
    return (DELTA_E_SIM_MAX - de)  # 0..100


def _weighted_score(components: Dict[str, Optional[float]], base_weights: Dict[str, float]) -> float:
    """
    Take available components (may be None) and base weights, renormalize to only the
    present components, and return a 0..100 score.
    """
    present = {k: v for k, v in components.items() if v is not None}
    if not present:
        return 0.0
    # Renormalize weights to present keys
    weight_sum = sum(base_weights[k] for k in present.keys())
    if weight_sum <= 0:
        # Equal weights fallback
        w = 1.0 / len(present)
        return sum(v * w for v in present.values())
    score = 0.0
    for k, val in present.items():
        w = base_weights[k] / weight_sum
        score += (val or 0.0) * w
    return score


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
        logger.info("[Recs] Start get_recommendations analysis_result_id=%s", analysis_result_id)

        analysis_result = self.user_analysis_repo.get_by_id(analysis_result_id)
        if not analysis_result:
            logger.info("[Recs] No analysis_result found for id=%s", analysis_result_id)
            return {"hijab": [], "clothes": []}

        logger.info(
            "[Recs] Found analysis_result id=%s face_shape_id=%s body_shape_id=%s bmi_category_id=%s",
            analysis_result_id, getattr(analysis_result, "face_shape_id", None),
            getattr(analysis_result, "body_shape_id", None),
            getattr(analysis_result, "bmi_category_id", None),
        )

        color_analysis = None
        if getattr(analysis_result, "color_analysis_id", None):
            color_analysis = self.color_analysis_repo.get_by_id(analysis_result.color_analysis_id)
            logger.info("[Recs] Color analysis: %s", getattr(analysis_result, "color_analysis_id", None))

        best_hexes = getattr(color_analysis, "best_colour", []) or []
        logger.info("[Recs] Best colours: %s", best_hexes)

        # Precompute LAB palette
        recommended_lab_colors: List[Iterable[float]] = []
        for hex_code in best_hexes:
            try:
                rgb = color_utils.hex_to_rgb(hex_code)
                recommended_lab_colors.append(color_utils.rgb_to_lab(rgb))
            except Exception:
                continue
        logger.info("[Recs] Processed %d recommended LAB colors", len(recommended_lab_colors))

        # Load all needed data
        all_products = self.product_repo.get_all()
        all_product_colors = self.product_color_repo.get_all()
        face_compat_data = self.face_shape_compat_repo.get_all()
        body_compat_data = self.body_shape_compat_repo.get_all()
        bmi_compat_data = self.bmi_compat_repo.get_all()

        logger.info(
            "[Recs] Loaded: %d products, %d product_colors, face=%d, body=%d, bmi=%d",
            len(all_products), len(all_product_colors), len(face_compat_data), len(body_compat_data), len(bmi_compat_data)
        )

        # Index compat scores
        face_scores = {(i.product_id, i.face_shape_id): float(i.compatibility_score) for i in face_compat_data}
        body_scores = {(i.product_id, i.body_shape_id): float(i.compatibility_score) for i in body_compat_data}
        bmi_scores = {(i.product_id, i.bmi_category_id): float(i.compatibility_score) for i in bmi_compat_data}

        # Colors per product
        product_colors_map = defaultdict(list)
        for c in all_product_colors:
            product_colors_map[c.product_id].append(c)

        # Prepare buckets
        hijab_ranked: List[Dict[str, Any]] = []
        clothes_ranked: List[Dict[str, Any]] = []

        for product in all_products:
            pdata = _safe_model_dump(product)
            category = (getattr(product, "category", None) or pdata.get("category") or "").strip()

            # Compute color similarity (0..100) and keep top color hexes
            color_similarity: Optional[float] = None
            color_recs: List[str] = []

            product_colors = product_colors_map.get(product.id, [])
            product_color_distances: List[Dict[str, Any]] = []

            if recommended_lab_colors and product_colors:
                for pcol in product_colors:
                    try:
                        prgb = color_utils.hex_to_rgb(pcol.hex_color)
                        plab = color_utils.rgb_to_lab(prgb)
                        min_de = min(color_utils.calculate_delta_e(plab, rec_lab) for rec_lab in recommended_lab_colors)
                        product_color_distances.append({"hex": pcol.hex_color, "distance": min_de})
                    except Exception:
                        continue

                product_color_distances.sort(key=lambda x: x["distance"])
                color_recs = [x["hex"] for x in product_color_distances[:5]]

                if product_color_distances:
                    color_similarity = _delta_e_to_similarity(product_color_distances[0]["distance"])
                else:
                    color_similarity = None
            else:
                # No palette or no colors — we just skip color signal
                color_similarity = None

            # Gather compatibility signals (0..100). Missing -> None
            face_val = body_val = bmi_val = None

            if _is_hijab_category(category):
                face_val = face_scores.get((product.id, getattr(analysis_result, "face_shape_id", None)))
                total = _weighted_score(
                    {"face": face_val, "color": color_similarity},
                    WEIGHTS["hijab"],
                )
                pdata["color_recommendations"] = color_recs
                pdata["score_breakdown"] = {
                    "face": face_val,
                    "color": color_similarity,
                }
                pdata["total_score"] = round(total, 4)
                hijab_ranked.append(pdata)

            elif _is_clothes_category(category):
                body_val = body_scores.get((product.id, getattr(analysis_result, "body_shape_id", None)))
                bmi_val = bmi_scores.get((product.id, getattr(analysis_result, "bmi_category_id", None)))
                total = _weighted_score(
                    {"body": body_val, "bmi": bmi_val, "color": color_similarity},
                    WEIGHTS["clothes"],
                )
                pdata["color_recommendations"] = color_recs
                pdata["score_breakdown"] = {
                    "body": body_val,
                    "bmi": bmi_val,
                    "color": color_similarity,
                }
                pdata["total_score"] = round(total, 4)
                clothes_ranked.append(pdata)

            else:
                # Category didn't match any bucket: we can optionally put it into clothes as a fallback.
                # Comment out if you want to exclude.
                body_val = body_scores.get((product.id, getattr(analysis_result, "body_shape_id", None)))
                bmi_val = bmi_scores.get((product.id, getattr(analysis_result, "bmi_category_id", None)))
                total = _weighted_score(
                    {"body": body_val, "bmi": bmi_val, "color": color_similarity},
                    WEIGHTS["clothes"],
                )
                pdata["color_recommendations"] = color_recs
                pdata["score_breakdown"] = {
                    "body": body_val,
                    "bmi": bmi_val,
                    "color": color_similarity,
                }
                pdata["total_score"] = round(total, 4)
                clothes_ranked.append(pdata)

        hijab_ranked.sort(key=lambda x: x.get("total_score", 0.0), reverse=True)
        clothes_ranked.sort(key=lambda x: x.get("total_score", 0.0), reverse=True)

        result = {
            "hijab": hijab_ranked[:TOP_K_HIJAB],
            "clothes": clothes_ranked[:TOP_K_CLOTHES],
        }

        logger.info("[Recs] Final results -> hijab=%d clothes=%d", len(result["hijab"]), len(result["clothes"]))
        logger.info("[Recs] Returning recommendations: hijab=%d clothes=%d", len(result["hijab"]), len(result["clothes"]))

        return result
