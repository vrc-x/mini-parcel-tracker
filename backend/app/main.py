import json, os
from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
import redis.asyncio as redis
from .database import Base, engine, get_session
from .models import Parcel, ParcelStatus
from .schemas import ParcelCreate, ParcelPage, ParcelRead, StatusUpdate

redis_client = None

@asynccontextmanager
async def lifespan(app: FastAPI):
    global redis_client
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    redis_client = redis.from_url(os.getenv("REDIS_URL", "redis://localhost:6379/0"), decode_responses=True)
    yield
    if redis_client: await redis_client.aclose()

app = FastAPI(title="Mini Parcel & Status Tracker API", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173"], allow_methods=["*"], allow_headers=["*"])

def clean(data: ParcelCreate):
    values = {k: v.strip() for k, v in data.model_dump().items()}
    if any(not v for v in values.values()):
        raise HTTPException(422, "All parcel fields must not be blank")
    return values

async def invalidate(parcel_id: int):
    if redis_client:
        await redis_client.delete(f"parcel:{parcel_id}")

def valid_transition(current: ParcelStatus, target: ParcelStatus):
    allowed = {
      ParcelStatus.PENDING: {ParcelStatus.PACKED, ParcelStatus.CANCELLED},
      ParcelStatus.PACKED: {ParcelStatus.SHIPPED, ParcelStatus.CANCELLED},
      ParcelStatus.SHIPPED: {ParcelStatus.DELIVERED},
      ParcelStatus.DELIVERED: set(), ParcelStatus.CANCELLED: set(),
    }
    return target in allowed[current]

@app.post("/parcels", response_model=ParcelRead, status_code=status.HTTP_201_CREATED)
async def create_parcel(data: ParcelCreate, session: AsyncSession = Depends(get_session)):
    parcel = Parcel(**clean(data), status=ParcelStatus.PENDING)
    session.add(parcel)
    try:
        await session.commit(); await session.refresh(parcel)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(409, "tracking_number already exists")
    return parcel

@app.get("/parcels", response_model=ParcelPage)
async def list_parcels(page: int = Query(1, ge=1), page_size: int = Query(10, ge=1, le=100), status: ParcelStatus | None = None, session: AsyncSession = Depends(get_session)):
    where = [Parcel.status == status] if status else []
    total = (await session.scalar(select(func.count()).select_from(Parcel).where(*where))) or 0
    rows = (await session.scalars(select(Parcel).where(*where).order_by(Parcel.created_at.desc()).offset((page-1)*page_size).limit(page_size))).all()
    return ParcelPage(items=rows, total=total, page=page, page_size=page_size)

@app.get("/parcels/{parcel_id}", response_model=ParcelRead)
async def get_parcel(parcel_id: int, session: AsyncSession = Depends(get_session)):
    key = f"parcel:{parcel_id}"
    if redis_client:
        cached = await redis_client.get(key)
        if cached: return json.loads(cached)
    parcel = await session.get(Parcel, parcel_id)
    if not parcel: raise HTTPException(404, "Parcel not found")
    result = ParcelRead.model_validate(parcel)
    if redis_client: await redis_client.setex(key, 300, result.model_dump_json())
    return result

@app.patch("/parcels/{parcel_id}/status", response_model=ParcelRead)
async def update_status(parcel_id: int, data: StatusUpdate, session: AsyncSession = Depends(get_session)):
    parcel = await session.get(Parcel, parcel_id)
    if not parcel: raise HTTPException(404, "Parcel not found")
    if not valid_transition(parcel.status, data.status):
        raise HTTPException(422, f"Cannot change status from {parcel.status.value} to {data.status.value}")
    parcel.status = data.status
    await session.commit(); await session.refresh(parcel); await invalidate(parcel_id)
    return parcel
