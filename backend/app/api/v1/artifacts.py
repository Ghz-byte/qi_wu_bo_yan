from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from typing import Optional, List
from uuid import UUID

from app.core.config import settings
from app.core.database import get_db
from app.core.cache import cache_get, cache_set, cache_delete, cache_invalidate_pattern
from app.models.artifact import Artifact
from app.models.schemas import (
    ArtifactCreate, ArtifactUpdate, ArtifactResponse, ArtifactListResponse,
    PaginationParams, MessageResponse
)

router = APIRouter()

# Cache key patterns
CACHE_ARTIFACT = "artifact:{}"          # artifact:{id}
CACHE_ARTIFACT_LIST = "artifact:list:{}" # artifact:list:{hash_of_filters}
CACHE_CATEGORIES = "artifact:categories"
CACHE_DYNASTIES = "artifact:dynasties"


def _build_filters(category=None, dynasty=None, search=None) -> list:
    """构建可复用的筛选条件列表"""
    conditions = []
    if category:
        conditions.append(Artifact.category == category)
    if dynasty:
        conditions.append(Artifact.dynasty == dynasty)
    if search:
        conditions.append(Artifact.name.ilike(f"%{search}%"))
    return conditions


@router.get("", response_model=ArtifactListResponse)
async def list_artifacts(
    category: Optional[str] = Query(None, description="按类别筛选"),
    dynasty: Optional[str] = Query(None, description="按朝代筛选"),
    search: Optional[str] = Query(None, description="搜索名称"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    """获取文物列表，支持分页和筛选"""
    conditions = _build_filters(category, dynasty, search)

    # Direct count query (avoid subquery overhead)
    count_query = select(func.count(Artifact.id))
    for cond in conditions:
        count_query = count_query.where(cond)
    total_result = await db.execute(count_query)
    total = total_result.scalar() or 0

    # Data query with pagination
    query = select(Artifact).order_by(Artifact.created_at.desc())
    for cond in conditions:
        query = query.where(cond)
    query = query.offset((page - 1) * page_size).limit(page_size)

    result = await db.execute(query)
    artifacts = result.scalars().all()

    return ArtifactListResponse(
        items=[ArtifactResponse.model_validate(a) for a in artifacts],
        total=total,
        page=page,
        page_size=page_size,
        pages=(total + page_size - 1) // page_size if total > 0 else 0,
    )


@router.post("", response_model=ArtifactResponse, status_code=201)
async def create_artifact(
    artifact_data: ArtifactCreate,
    db: AsyncSession = Depends(get_db),
):
    """创建新文物"""
    artifact = Artifact(**artifact_data.model_dump())
    db.add(artifact)
    await db.commit()
    await db.refresh(artifact)
    # 失效列表缓存和分类/朝代缓存
    await cache_invalidate_pattern("artifact:list:*")
    await cache_delete(CACHE_CATEGORIES)
    await cache_delete(CACHE_DYNASTIES)
    return ArtifactResponse.model_validate(artifact)


@router.get("/{artifact_id}", response_model=ArtifactResponse)
async def get_artifact(
    artifact_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    """获取单个文物详情（带缓存）"""
    cache_key = CACHE_ARTIFACT.format(artifact_id)

    # Try cache first
    cached = await cache_get(cache_key)
    if cached is not None:
        return ArtifactResponse(**cached)

    query = select(Artifact).where(Artifact.id == artifact_id)
    result = await db.execute(query)
    artifact = result.scalar_one_or_none()

    if not artifact:
        raise HTTPException(status_code=404, detail="文物不存在")

    response = ArtifactResponse.model_validate(artifact)
    await cache_set(cache_key, response.model_dump(), ttl=settings.cache_ttl_default)
    return response


@router.put("/{artifact_id}", response_model=ArtifactResponse)
async def update_artifact(
    artifact_id: UUID,
    artifact_data: ArtifactUpdate,
    db: AsyncSession = Depends(get_db),
):
    """更新文物信息"""
    query = select(Artifact).where(Artifact.id == artifact_id)
    result = await db.execute(query)
    artifact = result.scalar_one_or_none()

    if not artifact:
        raise HTTPException(status_code=404, detail="文物不存在")

    update_data = artifact_data.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(artifact, key, value)

    await db.commit()
    await db.refresh(artifact)

    # 失效相关缓存
    cache_key = CACHE_ARTIFACT.format(artifact_id)
    await cache_set(cache_key, ArtifactResponse.model_validate(artifact).model_dump(),
                    ttl=settings.cache_ttl_default)
    await cache_invalidate_pattern("artifact:list:*")
    await cache_delete(CACHE_CATEGORIES)
    await cache_delete(CACHE_DYNASTIES)

    return ArtifactResponse.model_validate(artifact)


@router.delete("/{artifact_id}", response_model=MessageResponse)
async def delete_artifact(
    artifact_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    """删除文物"""
    query = select(Artifact).where(Artifact.id == artifact_id)
    result = await db.execute(query)
    artifact = result.scalar_one_or_none()

    if not artifact:
        raise HTTPException(status_code=404, detail="文物不存在")

    await db.delete(artifact)
    await db.commit()

    # 失效所有相关缓存
    await cache_delete(CACHE_ARTIFACT.format(artifact_id))
    await cache_invalidate_pattern("artifact:list:*")
    await cache_delete(CACHE_CATEGORIES)
    await cache_delete(CACHE_DYNASTIES)

    return MessageResponse(message="文物删除成功")


@router.get("/categories/list")
async def list_categories(db: AsyncSession = Depends(get_db)):
    """获取所有文物类别（带缓存，1h TTL）"""
    cached = await cache_get(CACHE_CATEGORIES)
    if cached is not None:
        return cached

    query = select(Artifact.category, func.count(Artifact.id)).group_by(Artifact.category)
    result = await db.execute(query)
    categories = [{"name": row[0], "count": row[1]} for row in result.all() if row[0]]

    await cache_set(CACHE_CATEGORIES, categories, ttl=settings.cache_ttl_long)
    return categories


@router.get("/dynasties/list")
async def list_dynasties(db: AsyncSession = Depends(get_db)):
    """获取所有朝代（带缓存，1h TTL）"""
    cached = await cache_get(CACHE_DYNASTIES)
    if cached is not None:
        return cached

    query = select(Artifact.dynasty, func.count(Artifact.id)).group_by(Artifact.dynasty)
    result = await db.execute(query)
    dynasties = [{"name": row[0], "count": row[1]} for row in result.all() if row[0]]

    await cache_set(CACHE_DYNASTIES, dynasties, ttl=settings.cache_ttl_long)
    return dynasties
