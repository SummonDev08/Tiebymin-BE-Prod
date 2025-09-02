import uuid
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_

from app.schemas.celebrity import Celebrity, CelebrityCreate, CelebrityUpdate
from app.models.celebrity import CelebrityModel

class CelebrityRepository(ABC):
    @abstractmethod
    def get_all(self) -> List[Celebrity]:
        pass

    @abstractmethod
    def get_by_id(self, celebrity_id: uuid.UUID) -> Optional[Celebrity]:
        pass

    @abstractmethod
    def create(self, celebrity_data: CelebrityCreate) -> Celebrity:
        pass

    @abstractmethod
    def update(self, celebrity_id: uuid.UUID, celebrity_data: CelebrityUpdate) -> Optional[Celebrity]:
        pass

    @abstractmethod
    def delete(self, celebrity_id: uuid.UUID) -> bool:
        pass
    
    @abstractmethod
    def find_id_by_match(self, face_shape_id: uuid.UUID, color_analysis_id: uuid.UUID) -> Optional[uuid.UUID]:
        pass

class CelebrityRepositoryImpl(CelebrityRepository):
    def __init__(self, db_session: Session):
        self.db = db_session

    def get_all(self) -> List[Celebrity]:
        return self.db.query(CelebrityModel).order_by(CelebrityModel.name).all()

    def get_by_id(self, celebrity_id: uuid.UUID) -> Optional[Celebrity]:
        return self.db.query(CelebrityModel).filter(CelebrityModel.id == celebrity_id).first()

    def create(self, celebrity_data: CelebrityCreate) -> Celebrity:
        db_celebrity = CelebrityModel(**celebrity_data.dict())
        self.db.add(db_celebrity)
        self.db.commit()
        self.db.refresh(db_celebrity)
        return db_celebrity

    def update(self, celebrity_id: uuid.UUID, celebrity_data: CelebrityUpdate) -> Optional[Celebrity]:
        db_celebrity = self.db.query(CelebrityModel).filter(CelebrityModel.id == celebrity_id).first()
        if db_celebrity:
            update_data = celebrity_data.dict(exclude_unset=True)
            for key, value in update_data.items():
                setattr(db_celebrity, key, value)
            self.db.commit()
            self.db.refresh(db_celebrity)
        return db_celebrity

    def delete(self, celebrity_id: uuid.UUID) -> bool:
        db_celebrity = self.db.query(CelebrityModel).filter(CelebrityModel.id == celebrity_id).first()
        if db_celebrity:
            self.db.delete(db_celebrity)
            self.db.commit()
            return True
        return False

    def find_id_by_match(self, face_shape_id: uuid.UUID, color_analysis_id: uuid.UUID) -> Optional[uuid.UUID]:
        try:
            print(f"Searching for celebrity with face_shape_id: {face_shape_id}, color_analysis_id: {color_analysis_id}")
            
            celebrity = self.db.query(CelebrityModel).filter(
                and_(
                    CelebrityModel.faceshape_id == face_shape_id,
                    CelebrityModel.color_analysis_id == color_analysis_id
                )
            ).first()
            
            if celebrity:
                print(f"Found exact match: {celebrity.name} (ID: {celebrity.id})")
                return celebrity.id
            
            all_celebrities = self.db.query(CelebrityModel).all()
            print(f"Total celebrities in database: {len(all_celebrities)}")
            
            for celeb in all_celebrities[:5]:
                print(f"Celebrity: {celeb.name}, face_shape_id: {celeb.faceshape_id}, color_analysis_id: {celeb.color_analysis_id}")
            
            face_shape_matches = self.db.query(CelebrityModel).filter(
                CelebrityModel.faceshape_id == face_shape_id
            ).all()
            
            if face_shape_matches:
                print(f"Found {len(face_shape_matches)} celebrities with matching face shape")
                return face_shape_matches[0].id  
            
            color_matches = self.db.query(CelebrityModel).filter(
                CelebrityModel.color_analysis_id == color_analysis_id
            ).all()
            
            if color_matches:
                print(f"Found {len(color_matches)} celebrities with matching color analysis")
                return color_matches[0].id  
            
            any_celebrity = self.db.query(CelebrityModel).first()
            if any_celebrity:
                print(f"No matches found, returning random celebrity: {any_celebrity.name}")
                return any_celebrity.id
            
            print("No celebrities found in database at all")
            return None
            
        except Exception as e:
            print(f"Error in find_id_by_match: {e}")
            return None

    def debug_celebrity_data(self) -> Dict[str, Any]:
        try:
            total_count = self.db.query(CelebrityModel).count()
            
            unique_face_shapes = self.db.query(CelebrityModel.faceshape_id).distinct().all()
            unique_color_analyses = self.db.query(CelebrityModel.color_analysis_id).distinct().all()
            
            return {
                "total_celebrities": total_count,
                "unique_face_shape_ids": [str(fs[0]) for fs in unique_face_shapes if fs[0]],
                "unique_color_analysis_ids": [str(ca[0]) for ca in unique_color_analyses if ca[0]],
                "sample_celebrities": [
                    {
                        "name": c.name,
                        "face_shape_id": str(c.faceshape_id) if c.faceshape_id else None,
                        "color_analysis_id": str(c.color_analysis_id) if c.color_analysis_id else None
                    }
                    for c in self.db.query(CelebrityModel).limit(5).all()
                ]
            }
        except Exception as e:
            return {"error": str(e)}