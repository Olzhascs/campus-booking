from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db, get_read_db
from app.modules.users.deps import require_admin, require_any
from app.modules.users.models import Resource, ResourceType
from app.modules.users.schemas.schemas import ResourceTypeCreate, ResourceTypeOut

router = APIRouter(prefix="/resource-types", tags=["resource-types"])


@router.get("", response_model=list[ResourceTypeOut], dependencies=[Depends(require_any)])
def list_types(db: Session = Depends(get_read_db)):  # с реплики
    return db.scalars(select(ResourceType).order_by(ResourceType.id)).all()


@router.post("", response_model=ResourceTypeOut, status_code=status.HTTP_201_CREATED,
             dependencies=[Depends(require_admin)])
def create_type(payload: ResourceTypeCreate, db: Session = Depends(get_db)):
    if db.scalar(select(ResourceType).where(ResourceType.name == payload.name)):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Type already exists")
    rt = ResourceType(**payload.model_dump())
    db.add(rt)
    db.commit()
    db.refresh(rt)
    return rt


@router.delete("/{type_id}", status_code=status.HTTP_204_NO_CONTENT,
               dependencies=[Depends(require_admin)])
def delete_type(type_id: int, db: Session = Depends(get_db)):
    rt = db.get(ResourceType, type_id)
    if rt is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Type not found")
    if db.scalar(select(Resource).where(Resource.type_id == type_id)):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Type is used by resources")
    db.delete(rt)
    db.commit()
