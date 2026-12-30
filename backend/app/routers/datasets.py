import asyncio
import hashlib
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.deps import get_current_user, require_roles
from app.models import Dataset, DatasetFile, Role, User
from app.services import datasets
from app.services.datasets import FileError

router = APIRouter(prefix="/datasets", tags=["Fichiers Excel et CSV"])
can_import = require_roles(Role.ANALYST)


class TopValue(BaseModel):
    value: str
    count: int


class Column(BaseModel):
    name: str
    type: Literal["number", "date", "boolean", "text", "empty"]
    missing: int
    unique: int
    min: float | str | None
    max: float | str | None
    mean: float | None
    median: float | None
    total: float | None
    top: list[TopValue]


class FilePreview(BaseModel):
    sheet: str | None
    sheets: list[str]
    row_count: int
    columns: list[Column]
    notes: list[str]              # ce que le programme a compris ou changé
    rows: list[list[str | None]]  # les 20 premières lignes


class DatasetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    filename: str
    row_count: int
    created_at: datetime


class DatasetDetail(DatasetOut):
    columns: list[Column]
    rows: list[list[str | None]]


class Group(BaseModel):
    key: str | None
    others: bool
    value: float | None
    rows: int


async def _read(file: UploadFile, sheet: str | None, drop: list[str]) -> tuple[bytes, dict]:
    content = await file.read(datasets.MAX_BYTES + 1)
    try:  # dans un fil à part : un gros fichier ne bloque pas les autres utilisateurs
        return content, await asyncio.to_thread(datasets.read, file.filename or "", content, sheet or None, tuple(d for d in drop if d))
    except FileError as err:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(err))


async def _load(dataset_id: int, session: AsyncSession):
    dataset = await session.get(Dataset, dataset_id)
    if not dataset:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Fichier introuvable")
    content = await session.scalar(select(DatasetFile.content).where(DatasetFile.dataset_id == dataset_id))
    return dataset, await asyncio.to_thread(datasets.unpack, content, dataset.columns)


@router.post("/preview", response_model=FilePreview)
async def preview(file: UploadFile = File(), sheet: str | None = Form(None), drop: list[str] = Form([]), _: User = Depends(can_import)):
    """Montre ce que le programme comprend du fichier. Rien n'est enregistré."""
    _content, r = await _read(file, sheet, drop)
    return FilePreview(sheet=r["sheet"], sheets=r["sheets"], row_count=len(r["frame"]), columns=r["columns"], notes=r["notes"],
                       rows=datasets.preview(r["frame"]))


@router.post("", response_model=DatasetDetail, status_code=status.HTTP_201_CREATED)
async def save(file: UploadFile = File(), name: str = Form(min_length=1, max_length=150), sheet: str | None = Form(None),
               drop: list[str] = Form([]), user: User = Depends(can_import), session: AsyncSession = Depends(get_session)):
    """Enregistre le tableau nettoyé (pas le fichier d'origine). Le même fichier n'est importé qu'une fois."""
    content, r = await _read(file, sheet, drop)
    checksum = hashlib.sha256(content + (r["sheet"] or "").encode()).hexdigest()
    dataset = Dataset(name=name.strip() or file.filename, filename=(file.filename or "")[-255:], checksum=checksum,
                      row_count=len(r["frame"]), columns=r["columns"], created_by=user.id)
    session.add(dataset)
    try:
        await session.flush()
    except IntegrityError:
        await session.rollback()
        known = await session.scalar(select(Dataset.name).where(Dataset.checksum == checksum))
        raise HTTPException(status.HTTP_409_CONFLICT, f"Ce fichier est déjà importé, sous le nom « {known} »")
    session.add(DatasetFile(dataset_id=dataset.id, content=datasets.pack(r["frame"])))
    await session.commit()
    await session.refresh(dataset)
    return DatasetDetail(**DatasetOut.model_validate(dataset).model_dump(), columns=dataset.columns, rows=datasets.preview(r["frame"]))


@router.get("", response_model=list[DatasetOut])
async def list_datasets(_: User = Depends(get_current_user), session: AsyncSession = Depends(get_session)):
    return (await session.scalars(select(Dataset).order_by(Dataset.id.desc()))).all()


@router.get("/{dataset_id}", response_model=DatasetDetail)
async def detail(dataset_id: int, _: User = Depends(get_current_user), session: AsyncSession = Depends(get_session)):
    dataset, frame = await _load(dataset_id, session)
    return DatasetDetail(**DatasetOut.model_validate(dataset).model_dump(), columns=dataset.columns, rows=datasets.preview(frame))


@router.get("/{dataset_id}/aggregate", response_model=list[Group])
async def aggregate(dataset_id: int, group: str, measure: str | None = None,
                    how: Literal["count", "sum", "mean", "median", "min", "max"] = "count",
                    step: Literal["day", "week", "month", "year"] = "month", limit: int = Query(12, ge=1, le=50),
                    _: User = Depends(get_current_user), session: AsyncSession = Depends(get_session)):
    """De quoi tracer un graphique : par exemple le total (how=sum) des montants (measure) par catégorie (group)."""
    dataset, frame = await _load(dataset_id, session)
    try:
        return datasets.aggregate(frame, dataset.columns, group, measure, how, step, limit)
    except FileError as err:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(err))


@router.delete("/{dataset_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete(dataset_id: int, _: User = Depends(can_import), session: AsyncSession = Depends(get_session)):
    dataset = await session.get(Dataset, dataset_id)
    if not dataset:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Fichier introuvable")
    await session.delete(dataset)
    await session.commit()
