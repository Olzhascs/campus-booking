from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.db import get_db, get_read_db
from app.modules.users.deps import require_admin, require_any
from app.modules.users.models import Resource, ResourceType
from app.modules.users.schemas.schemas import ResourceCreate, ResourceList, ResourceOut, ResourceUpdate

router = APIRouter(prefix="/resources", tags=["resources"])


def _check_type(db: Session, type_id: int) -> None:
    if db.get(ResourceType, type_id) is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="resource_type not found")


@router.get("", response_model=ResourceList, dependencies=[Depends(require_any)])
def list_resources(
    db: Session = Depends(get_read_db),  # чтение списка — с реплики (Участник №3)
    type_id: int | None = Query(None, description="Фильтр по типу помещения"),
    type_name: str | None = Query(None, description="Фильтр по названию типа, напр. lecture_hall"),
    min_capacity: int | None = Query(None, ge=1, description="Вместимость не меньше"),
    max_capacity: int | None = Query(None, ge=1, description="Вместимость не больше"),
    building: str | None = Query(None),
    is_active: bool | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
):
    stmt = select(Resource).join(ResourceType)
    count_stmt = select(func.count(Resource.id)).join(ResourceType)

    filters = []
    if type_id is not None:
        filters.append(Resource.type_id == type_id)
    if type_name is not None:
        filters.append(ResourceType.name == type_name)
    if min_capacity is not None:
        filters.append(Resource.capacity >= min_capacity)
    if max_capacity is not None:
        filters.append(Resource.capacity <= max_capacity)
    if building is not None:
        filters.append(Resource.building == building)
    if is_active is not None:
        filters.append(Resource.is_active.is_(is_active))

    for f in filters:
        stmt = stmt.where(f)
        count_stmt = count_stmt.where(f)

    total = db.scalar(count_stmt) or 0
    items = db.scalars(stmt.order_by(Resource.id).offset(skip).limit(limit)).unique().all()
    return ResourceList(total=total, items=list(items))


@router.get("/{resource_id}", response_model=ResourceOut, dependencies=[Depends(require_any)])
def get_resource(resource_id: int, db: Session = Depends(get_db)):
    resource = db.get(Resource, resource_id)
    if resource is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resource not found")
    return resource


@router.post("", response_model=ResourceOut, status_code=status.HTTP_201_CREATED,
             dependencies=[Depends(require_admin)])
def create_resource(payload: ResourceCreate, db: Session = Depends(get_db)):
    _check_type(db, payload.type_id)
    duplicate = db.scalar(
        select(Resource).where(Resource.building == payload.building, Resource.code == payload.code)
    )
    if duplicate:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Resource {payload.code} already exists in building {payload.building}",
        )
    resource = Resource(**payload.model_dump())
    db.add(resource)
    db.commit()
    db.refresh(resource)
    return resource


@router.put("/{resource_id}", response_model=ResourceOut, dependencies=[Depends(require_admin)])
def update_resource(resource_id: int, payload: ResourceUpdate, db: Session = Depends(get_db)):
    resource = db.get(Resource, resource_id)
    if resource is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resource not found")

    data = payload.model_dump(exclude_unset=True)
    if "type_id" in data and data["type_id"] is not None:
        _check_type(db, data["type_id"])

    for field, value in data.items():
        setattr(resource, field, value)
    db.commit()
    db.refresh(resource)
    return resource


@router.delete("/{resource_id}", status_code=status.HTTP_204_NO_CONTENT,
               dependencies=[Depends(require_admin)])
def delete_resource(resource_id: int, db: Session = Depends(get_db)):
    resource = db.get(Resource, resource_id)
    if resource is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resource not found")
    db.delete(resource)
    try:
        db.commit()
    except IntegrityError:
        # на помещение ссылаются брони (bookings.room_id -> resources.id)
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Resource has bookings; deactivate it (is_active=false) instead of deleting",
        )
