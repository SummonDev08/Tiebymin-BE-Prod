import uuid
from abc import ABC, abstractmethod
from typing import List, Optional
from sqlalchemy.orm import Session
import logging

from app.schemas.product import Product, ProductCreate, ProductUpdate
from app.models.product import ProductModel

logger = logging.getLogger(__name__)

class ProductRepository(ABC):
    @abstractmethod
    def get_all(self) -> List[Product]:
        pass

    @abstractmethod
    def get_by_id(self, product_id: uuid.UUID) -> Optional[Product]:
        pass

    @abstractmethod
    def create(self, product_data: ProductCreate) -> Product:
        pass

    @abstractmethod
    def update(self, product_id: uuid.UUID, product_data: ProductUpdate) -> Optional[Product]:
        pass

    @abstractmethod
    def delete(self, product_id: uuid.UUID) -> bool:
        pass

class ProductRepositoryImpl(ProductRepository):
    def __init__(self, db_session: Session):
        self.db = db_session

    def get_all(self) -> List[Product]:
        try:
            products = self.db.query(ProductModel).order_by(ProductModel.name).all()
            logger.info(f"Retrieved {len(products)} products from database")
            return products
        except Exception as e:
            logger.error(f"Error retrieving all products: {e}")
            return []

    def get_by_id(self, product_id: uuid.UUID) -> Optional[Product]:
        try:
            product = self.db.query(ProductModel).filter(ProductModel.id == product_id).first()
            if product:
                logger.debug(f"Found product: {product.name}")
            else:
                logger.warning(f"No product found with id: {product_id}")
            return product
        except Exception as e:
            logger.error(f"Error retrieving product {product_id}: {e}")
            return None

    def create(self, product_data: ProductCreate) -> Product:
        try:
            db_product = ProductModel(**product_data.dict())
            self.db.add(db_product)
            self.db.commit()
            self.db.refresh(db_product)
            logger.info(f"Created product: {db_product.name}")
            return db_product
        except Exception as e:
            logger.error(f"Error creating product: {e}")
            self.db.rollback()
            raise

    def update(self, product_id: uuid.UUID, product_data: ProductUpdate) -> Optional[Product]:
        try:
            db_product = self.db.query(ProductModel).filter(ProductModel.id == product_id).first()
            if db_product:
                update_data = product_data.dict(exclude_unset=True)
                for key, value in update_data.items():
                    setattr(db_product, key, value)
                self.db.commit()
                self.db.refresh(db_product)
                logger.info(f"Updated product: {db_product.name}")
            else:
                logger.warning(f"Product not found for update: {product_id}")
            return db_product
        except Exception as e:
            logger.error(f"Error updating product {product_id}: {e}")
            self.db.rollback()
            return None

    def delete(self, product_id: uuid.UUID) -> bool:
        try:
            db_product = self.db.query(ProductModel).filter(ProductModel.id == product_id).first()
            if db_product:
                self.db.delete(db_product)
                self.db.commit()
                logger.info(f"Deleted product: {db_product.name}")
                return True
            else:
                logger.warning(f"Product not found for deletion: {product_id}")
                return False
        except Exception as e:
            logger.error(f"Error deleting product {product_id}: {e}")
            self.db.rollback()
            return False