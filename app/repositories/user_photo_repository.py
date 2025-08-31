import uuid
from typing import List, Optional
from sqlalchemy.orm import Session
from urllib.parse import unquote
import os

from app.schemas.user_photo import UserPhoto, UserPhotoCreate, UserPhotoUpdate
from app.models.user_photo import UserPhotoModel
from app.services.storage.storage_service import build_public_url

class UserPhotoRepository:
    def get_all(self) -> List[UserPhoto]: ...
    def get_by_id(self, photo_id: uuid.UUID) -> Optional[UserPhoto]: ...
    def get_by_analysis_result_id(self, analysis_result_id: uuid.UUID) -> List[UserPhoto]: ...
    def create(self, photo_data: UserPhotoCreate) -> UserPhoto: ...
    def update(self, photo_id: uuid.UUID, photo_data: UserPhotoUpdate) -> Optional[UserPhoto]: ...
    def delete(self, photo_id: uuid.UUID) -> bool: ...

class UserPhotoRepositoryImpl(UserPhotoRepository):
    def __init__(self, db_session: Session):
        self.db = db_session
        self.bucket_name = os.getenv("S3_BUCKET", os.getenv("MINIO_BUCKET", "user-photos"))

    def _to_object_key(self, file_path: str) -> str:
        if not file_path:
            return ""
        raw = unquote(file_path.lstrip("/"))
        if self.bucket_name and raw.startswith(f"{self.bucket_name}/"):
            raw = raw[len(self.bucket_name) + 1:]
        return raw

    def _present_url(self, file_path_or_key: str) -> str:
        key = self._to_object_key(file_path_or_key)
        return build_public_url(key)

    def get_all(self) -> List[UserPhoto]:
        rows = self.db.query(UserPhotoModel).order_by(UserPhotoModel.uploaded_at.desc()).all()
        for r in rows:
            r.file_path = self._present_url(r.file_path)
        return rows

    def get_by_id(self, photo_id: uuid.UUID) -> Optional[UserPhoto]:
        r = self.db.query(UserPhotoModel).filter(UserPhotoModel.id == photo_id).first()
        if r:
            r.file_path = self._present_url(r.file_path)
        return r

    def get_by_analysis_result_id(self, analysis_result_id: uuid.UUID) -> List[UserPhoto]:
        rows = self.db.query(UserPhotoModel).filter(
            UserPhotoModel.analysis_result_id == analysis_result_id
        ).all()
        for r in rows:
            r.file_path = self._present_url(r.file_path)
        return rows

    def create(self, photo_data: UserPhotoCreate) -> UserPhoto:
        photo_data.file_path = self._to_object_key(photo_data.file_path)
        row = UserPhotoModel(**photo_data.dict())
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        row.file_path = self._present_url(row.file_path)
        return row

    def update(self, photo_id: uuid.UUID, photo_data: UserPhotoUpdate) -> Optional[UserPhoto]:
        row = self.db.query(UserPhotoModel).filter(UserPhotoModel.id == photo_id).first()
        if not row:
            return None

        data = photo_data.dict(exclude_unset=True)
        if "file_path" in data and data["file_path"] is not None:
            data["file_path"] = self._to_object_key(data["file_path"])

        for k, v in data.items():
            setattr(row, k, v)

        self.db.commit()
        self.db.refresh(row)
        row.file_path = self._present_url(row.file_path)
        return row

    def delete(self, photo_id: uuid.UUID) -> bool:
        row = self.db.query(UserPhotoModel).filter(UserPhotoModel.id == photo_id).first()
        if not row:
            return False
        self.db.delete(row)
        self.db.commit()
        return True
