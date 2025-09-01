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

    def _format_product(self, product: Any, colors: List[str], total_score: float) -> Dict[str, Any]:
        """Format product data for API response"""
        images = getattr(product, "images", [])
        thumbnail_url = images[0] if images and isinstance(images, list) and len(images) > 0 else None
        
        return {
            "id": str(product.id),
            "name": product.name,
            "category": product.category.lower(),
            "description": product.description,
            "current_price": float(product.current_price),
            "original_price": float(product.original_price),
            "discount_percentage": float(product.discount_percentage) if product.discount_percentage else None,
            "brand": product.brand,
            "product_link": product.product_link,
            "thumbnail_url": thumbnail_url,
            "average_rating": float(product.average_rating),
            "total_reviews": product.total_reviews,
            "size_range": product.size_range,
            "stock_quantity": product.stock_quantity,
            "color_recommendations": colors,
            "total_compatibility_score": total_score
        }

    def _get_color_recommendations(self, product_id: uuid.UUID, recommended_lab_colors: List[List[float]], product_colors_map: Dict) -> List[str]:
        """Get top 5 color recommendations for a product"""
        product_colors = product_colors_map.get(product_id, [])
        if not recommended_lab_colors or not product_colors:
            return []

        color_distances = []
        for color_obj in product_colors:
            hex_color = getattr(color_obj, "hex_color", None)
            if not hex_color:
                continue
                
            try:
                product_rgb = color_utils.hex_to_rgb(hex_color)
                product_lab = color_utils.rgb_to_lab(product_rgb)
                min_distance = min(
                    color_utils.calculate_delta_e(product_lab, rec_lab)
                    for rec_lab in recommended_lab_colors
                )
                color_distances.append({"hex": hex_color, "distance": min_distance})
            except Exception:
                continue

        # Sort by distance and return top 5 hex colors
        sorted_colors = sorted(color_distances, key=lambda x: x["distance"])
        return [c["hex"] for c in sorted_colors[:5]]

    def _calculate_compatibility_scores(self, analysis_result) -> Dict[str, Dict]:
        """Calculate all compatibility scores"""
        # Get compatibility data
        face_compat_data = self.face_shape_compat_repo.get_all()
        body_compat_data = self.body_shape_compat_repo.get_all()
        bmi_compat_data = self.bmi_compat_repo.get_all()

        # Build score dictionaries
        face_scores = {item.product_id: item.compatibility_score 
                      for item in face_compat_data 
                      if item.face_shape_id == analysis_result.face_shape_id}
        
        body_scores = {item.product_id: item.compatibility_score 
                      for item in body_compat_data 
                      if item.body_shape_id == analysis_result.body_shape_id}
        
        bmi_scores = {item.product_id: item.compatibility_score 
                     for item in bmi_compat_data 
                     if item.bmi_category_id == analysis_result.bmi_category_id}

        return {
            "face_scores": face_scores,
            "body_scores": body_scores,
            "bmi_scores": bmi_scores
        }

    def get_recommendations(self, analysis_result_id: uuid.UUID) -> Dict[str, List[Dict[str, Any]]]:
        """Get product recommendations based on total compatibility scores"""
        try:
            # Get analysis result
            analysis_result = self.user_analysis_repo.get_by_id(analysis_result_id)
            if not analysis_result:
                return {"hijab": [], "clothes": []}

            # Get recommended colors in LAB format
            recommended_lab_colors = []
            if analysis_result.color_analysis_id:
                color_analysis = self.color_analysis_repo.get_by_id(analysis_result.color_analysis_id)
                if color_analysis and color_analysis.best_colour:
                    best_colours = color_analysis.best_colour
                    if isinstance(best_colours, str):
                        best_colours = [best_colours]
                    
                    for hex_code in best_colours:
                        try:
                            rgb = color_utils.hex_to_rgb(hex_code)
                            recommended_lab_colors.append(color_utils.rgb_to_lab(rgb))
                        except Exception:
                            continue

            # Get all products and colors
            all_products = self.product_repo.get_all()
            all_product_colors = self.product_color_repo.get_all()

            # Create product colors mapping
            product_colors_map = defaultdict(list)
            for color in all_product_colors:
                product_colors_map[color.product_id].append(color)

            # Calculate compatibility scores
            scores = self._calculate_compatibility_scores(analysis_result)
            
            # Process products
            hijab_recommendations = []
            clothes_recommendations = []

            for product in all_products:
                if not getattr(product, "is_active", True):
                    continue

                category = product.category.lower().strip()
                
                # Get color recommendations
                color_recs = self._get_color_recommendations(
                    product.id, recommended_lab_colors, product_colors_map
                )

                # Calculate total compatibility score based on category
                if category == "hijab":
                    # For hijabs: use face shape compatibility
                    total_score = scores["face_scores"].get(product.id, 0)
                    
                    if total_score > 0:  # Only include products with actual compatibility scores
                        hijab_recommendations.append(
                            self._format_product(product, color_recs, float(total_score))
                        )

                elif category in ["clothes", "clothing", "apparel"]:
                    # For clothes: sum body shape + BMI compatibility
                    body_score = scores["body_scores"].get(product.id, 0)
                    bmi_score = scores["bmi_scores"].get(product.id, 0)
                    total_score = body_score + bmi_score
                    
                    if total_score > 0:  # Only include products with actual compatibility scores
                        clothes_recommendations.append(
                            self._format_product(product, color_recs, float(total_score))
                        )

            # Sort by total compatibility score (highest first)
            hijab_recommendations.sort(key=lambda x: x["total_compatibility_score"], reverse=True)
            clothes_recommendations.sort(key=lambda x: x["total_compatibility_score"], reverse=True)

            # Return top 3 of each category
            return {
                "hijab": hijab_recommendations[:3],
                "clothes": clothes_recommendations[:3]
            }

        except Exception as e:
            logger.error(f"Error getting recommendations: {e}", exc_info=True)
            return {"hijab": [], "clothes": []}
