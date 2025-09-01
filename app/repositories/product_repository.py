import uuid
from abc import ABC, abstractmethod
from typing import List, Optional

from sqlalchemy.orm import Session

from app.schemas.product import Product as ProductSchema, ProductCreate, ProductUpdate
from app.models.product import ProductModel


class ProductRepository(ABC):
    @abstractmethod
    def get_all(self) -> List[ProductSchema]:
        ...

    @abstractmethod
    def get_by_id(self, product_id: uuid.UUID) -> Optional[ProductSchema]:
        ...

    @abstractmethod
    def create(self, product_data: ProductCreate) -> ProductSchema:
        ...

    @abstractmethod
    def update(self, product_id: uuid.UUID, product_data: ProductUpdate) -> Optional[ProductSchema]:
        ...

    @abstractmethod
    def delete(self, product_id: uuid.UUID) -> bool:
        ...


class SQLAlchemyProductRepository(ProductRepository):

    def __init__(self, db_session: Session):
        self.db = db_session

    def _to_schema(self, instance: ProductModel) -> ProductSchema:
        return ProductSchema.model_validate(instance, from_attributes=True)

    def get_all(self) -> List[ProductSchema]:
        rows = self.db.query(ProductModel).order_by(ProductModel.name).all()
        return [self._to_schema(r) for r in rows]

    def get_by_id(self, product_id: uuid.UUID) -> Optional[ProductSchema]:
        row = self.db.query(ProductModel).filter(ProductModel.id == product_id).first()
        return self._to_schema(row) if row else None

    def create(self, product_data: ProductCreate) -> ProductSchema:
        db_product = ProductModel(**product_data.model_dump(exclude_none=True))
        self.db.add(db_product)
        self.db.commit()
        self.db.refresh(db_product)
        return self._to_schema(db_product)

    def update(self, product_id: uuid.UUID, product_data: ProductUpdate) -> Optional[ProductSchema]:
        db_product = self.db.query(ProductModel).filter(ProductModel.id == product_id).first()
        if not db_product:
            return None
        for k, v in product_data.model_dump(exclude_unset=True).items():
            setattr(db_product, k, v)
        self.db.commit()
        self.db.refresh(db_product)
        return self._to_schema(db_product)

    def delete(self, product_id: uuid.UUID) -> bool:
        db_product = self.db.query(ProductModel).filter(ProductModel.id == product_id).first()
        if not db_product:
            return False
        self.db.delete(db_product)
        self.db.commit()
        return True
