import uuid
from typing import List, Dict, Any, Optional
from collections import defaultdict
import logging

from app.utils import color_utils

from app.repositories.user_analysis_result_repository import UserAnalysisResultRepository
from app.repositories.product_repository import ProductRepository
from app.repositories.product_color_repository import ProductColorRepository
from app.repositories.color_analysis_repository import ColorAnalysisRepository
from app.repositories.product_face_shape_compatibility_repository import ProductFaceShapeCompatibilityRepository
from app.repositories.product_body_shape_compatibility_repository import ProductBodyShapeCompatibilityRepository
from app.repositories.product_bmi_compatibility_repository import ProductBmiCompatibilityRepository

logger = logging.getLogger(__name__)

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

    def _safe_product_dict(self, product: Any) -> Dict[str, Any]:
        # Get the first image from the images JSON array for thumbnail
        images = getattr(product, "images", [])
        thumbnail_url = None
        if images and isinstance(images, list) and len(images) > 0:
            thumbnail_url = images[0] if isinstance(images[0], str) else None
        
        return {
            "id": str(getattr(product, "id", None)) if getattr(product, "id", None) else None,
            "name": getattr(product, "name", None),
            "category": (getattr(product, "category", "") or "").lower(),
            "description": getattr(product, "description", None),
            "price": getattr(product, "current_price", None),  # Changed from 'price' to 'current_price'
            "original_price": getattr(product, "original_price", None),
            "discount_percentage": getattr(product, "discount_percentage", None),
            "brand": getattr(product, "brand", None),
            "product_link": getattr(product, "product_link", None),
            "thumbnail_url": thumbnail_url,  # Extract from images JSON
            "average_rating": getattr(product, "average_rating", None),
            "total_reviews": getattr(product, "total_reviews", None),
            "size_range": getattr(product, "size_range", None),
            "stock_quantity": getattr(product, "stock_quantity", None),
        }

    def get_recommendations(self, analysis_result_id: uuid.UUID) -> Dict[str, List[Dict[str, Any]]]:
        try:
            logger.info(f"Getting recommendations for analysis_result_id: {analysis_result_id}")
            
            # Get analysis result
            analysis_result = self.user_analysis_repo.get_by_id(analysis_result_id)
            if not analysis_result:
                logger.warning(f"No analysis result found for id: {analysis_result_id}")
                return {"hijab": [], "clothes": []}

            logger.info(f"Found analysis result: {analysis_result}")

            # Get color analysis details
            color_analysis_details = None
            if getattr(analysis_result, "color_analysis_id", None):
                color_analysis_details = self.color_analysis_repo.get_by_id(analysis_result.color_analysis_id)
                logger.info(f"Color analysis details: {color_analysis_details}")

            # Process recommended colors
            recommended_lab_colors: List[List[float]] = []
            if color_analysis_details and getattr(color_analysis_details, "best_colour", None):
                best_colours = color_analysis_details.best_colour
                # Handle if best_colour is a string, list, or other format
                if isinstance(best_colours, str):
                    best_colours = [best_colours]
                elif not isinstance(best_colours, (list, tuple)):
                    best_colours = list(best_colours) if best_colours else []
                
                logger.info(f"Best colours: {best_colours}")
                
                for hex_code in best_colours:
                    try:
                        if hex_code and isinstance(hex_code, str):
                            rgb = color_utils.hex_to_rgb(hex_code)
                            recommended_lab_colors.append(color_utils.rgb_to_lab(rgb))
                    except (ValueError, IndexError, TypeError) as e:
                        logger.warning(f"Error processing color {hex_code}: {e}")
                        continue

            logger.info(f"Processed {len(recommended_lab_colors)} recommended LAB colors")

            # Get all data
            all_products = self.product_repo.get_all()
            all_product_colors = self.product_color_repo.get_all()
            face_compat_data = self.face_shape_compat_repo.get_all()
            body_compat_data = self.body_shape_compat_repo.get_all()
            bmi_compat_data = self.bmi_compat_repo.get_all()

            logger.info(f"Found {len(all_products)} products, {len(all_product_colors)} product colors")

            # Create compatibility score mappings
            face_scores = {
                (item.product_id, item.face_shape_id): item.compatibility_score
                for item in face_compat_data
            }
            body_scores = {
                (item.product_id, item.body_shape_id): item.compatibility_score
                for item in body_compat_data
            }
            bmi_scores = {
                (item.product_id, item.bmi_category_id): item.compatibility_score
                for item in bmi_compat_data
            }

            # Create product colors mapping
            product_colors_map: Dict[Any, List[Any]] = defaultdict(list)
            for color in all_product_colors:
                product_colors_map[color.product_id].append(color)

            ranked_hijabs: List[Dict[str, Any]] = []
            ranked_clothes: List[Dict[str, Any]] = []

            # Process each product
            for product in all_products:
                try:
                    p: Dict[str, Any] = self._safe_product_dict(product)

                    # Skip if id or category not valid
                    if not p["id"] or not p["category"]:
                        logger.debug(f"Skipping product with invalid id or category: {p}")
                        continue

                    product_available_colors = product_colors_map.get(p["id"], [])
                    logger.debug(f"Product {p['name']} has {len(product_available_colors)} colors")

                    # Calculate color distances (DeltaE) against user's best colors
                    product_color_distances: List[Dict[str, Any]] = []
                    if recommended_lab_colors and product_available_colors:
                        for p_color in product_available_colors:
                            hex_str: Optional[str] = getattr(p_color, "hex_color", None)
                            if not hex_str:
                                continue
                            try:
                                product_rgb = color_utils.hex_to_rgb(hex_str)
                                product_lab = color_utils.rgb_to_lab(product_rgb)
                                min_distance = min(
                                    color_utils.calculate_delta_e(product_lab, rec_lab)
                                    for rec_lab in recommended_lab_colors
                                )
                                product_color_distances.append(
                                    {"hex": hex_str, "distance": float(min_distance)}
                                )
                            except (ValueError, IndexError, TypeError) as e:
                                logger.warning(f"Error processing product color {hex_str}: {e}")
                                continue

                    # Sort colors by distance and get top 5
                    sorted_product_colors = sorted(product_color_distances, key=lambda c: c["distance"])
                    top_5_colors = [c["hex"] for c in sorted_product_colors[:5]]
                    p["color_recommendations"] = top_5_colors

                    # Process hijab products
                    if p["category"] == "hijab":
                        face_shape_id = getattr(analysis_result, "face_shape_id", None)
                        # Convert UUID to match the key format
                        product_uuid = uuid.UUID(p["id"]) if isinstance(p["id"], str) else p["id"]
                        total_score = face_scores.get((product_uuid, face_shape_id), 0)
                        
                        logger.debug(f"Hijab {p['name']}: face_shape_id={face_shape_id}, score={total_score}, colors={len(top_5_colors)}")
                        
                        # More lenient condition: include if there's a face compatibility score OR color recommendations
                        if total_score > 0 or top_5_colors:
                            p["total_compatibility_score"] = float(total_score) if total_score > 0 else 0.1  # Small default score for color-only matches
                            ranked_hijabs.append(p)
                            logger.info(f"Added hijab: {p['name']} with score: {p['total_compatibility_score']}")

                    # Process clothes products
                    elif p["category"] == "clothes":
                        body_shape_id = getattr(analysis_result, "body_shape_id", None)
                        bmi_category_id = getattr(analysis_result, "bmi_category_id", None)
                        
                        # Convert UUID to match the key format
                        product_uuid = uuid.UUID(p["id"]) if isinstance(p["id"], str) else p["id"]
                        score1 = body_scores.get((product_uuid, body_shape_id), 0)
                        score2 = bmi_scores.get((product_uuid, bmi_category_id), 0)
                        total_score = (score1 or 0) + (score2 or 0)
                        
                        logger.debug(f"Clothes {p['name']}: body_shape_id={body_shape_id}, bmi_category_id={bmi_category_id}, scores=({score1}, {score2}), colors={len(top_5_colors)}")
                        
                        # More lenient condition: include if there's any compatibility score OR color recommendations
                        if total_score > 0 or top_5_colors:
                            p["total_compatibility_score"] = float(total_score) if total_score > 0 else 0.1  # Small default score for color-only matches
                            ranked_clothes.append(p)
                            logger.info(f"Added clothes: {p['name']} with score: {p['total_compatibility_score']}")

                except Exception as e:
                    logger.error(f"Error processing product {getattr(product, 'name', 'unknown')}: {e}")
                    continue

            # Sort by compatibility score (descending)
            sorted_hijabs = sorted(ranked_hijabs, key=lambda x: x["total_compatibility_score"], reverse=True)
            sorted_clothes = sorted(ranked_clothes, key=lambda x: x["total_compatibility_score"], reverse=True)

            logger.info(f"Final results: {len(sorted_hijabs)} hijabs, {len(sorted_clothes)} clothes")

            result = {
                "hijab": sorted_hijabs[:3],
                "clothes": sorted_clothes[:3],
            }
            
            logger.info(f"Returning recommendations: {result}")
            return result

        except Exception as e:
            logger.error(f"Error in get_recommendations: {e}")
            return {"hijab": [], "clothes": []}