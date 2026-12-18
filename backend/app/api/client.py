from fastapi import APIRouter, Depends
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.database import get_db
from app.models import Broadcast, BroadcastClick, Transaction, User
from app.schemas import (
    BroadcastClickRequest,
    ClientHistoryItem,
    CouponItem,
    QRTokenResponse,
    RewardTierItem,
    UserProfileResponse,
)
from app.security import get_current_user
from app.services.loyalty import (
    STAMPS_TARGET,
    ensure_default_tiers,
    get_active_coupons,
    is_shift_open_db,
    issue_qr_token,
    sync_quarter_spend,
)

router = APIRouter(prefix="/api", tags=["client"])


@router.get("/me", response_model=UserProfileResponse)
async def get_me(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> UserProfileResponse:
    if sync_quarter_spend(user, settings.tz):
        await db.commit()
        await db.refresh(user)
    tiers = await ensure_default_tiers(db)
    active_coupons = await get_active_coupons(db, user.id)

    return UserProfileResponse(
        id=user.id,
        telegram_id=user.telegram_id,
        first_name=user.first_name,
        last_name=user.last_name,
        username=user.username,
        created_at=user.created_at,
        role=user.role,  # type: ignore[arg-type]
        barista_name=user.barista_name,
        stamps_count=user.stamps_count,
        stamps_target=STAMPS_TARGET,
        current_cycle_spent_uzs=user.current_cycle_spent_uzs,
        free_coffees=len(active_coupons),
        coupons=[
            CouponItem(
                id=c.id,
                tier=t.tier,
                title=t.title,
                drinks_description=t.drinks_description,
                created_at=c.created_at,
            )
            for c, t in active_coupons
        ],
        tiers=[
            RewardTierItem(
                tier=t.tier,
                min_spent_uzs=t.min_spent_uzs,
                title=t.title,
                drinks_description=t.drinks_description,
            )
            for t in tiers
        ],
        is_shift_open=await is_shift_open_db(db),
        coffee_shop_name=settings.coffee_shop_name,
    )


@router.get("/history", response_model=list[ClientHistoryItem])
async def get_history(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ClientHistoryItem]:
    rows = (
        await db.execute(
            select(Transaction)
            .where(Transaction.client_id == user.id)
            .order_by(Transaction.created_at.desc(), Transaction.id.desc())
            .limit(50)
        )
    ).scalars().all()
    return [
        ClientHistoryItem(
            id=tx.id,
            action=tx.action,  # type: ignore[arg-type]
            amount_uzs=tx.amount_uzs,
            created_at=tx.created_at,
        )
        for tx in rows
    ]


@router.post("/qr", response_model=QRTokenResponse)
async def create_qr(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> QRTokenResponse:
    qr = await issue_qr_token(db, user, ttl_seconds=settings.qr_ttl_seconds)
    return QRTokenResponse(
        token=qr.token,
        expires_at=qr.expires_at,
        ttl_seconds=settings.qr_ttl_seconds,
    )


@router.post("/broadcast-click")
async def track_broadcast_click(
    payload: BroadcastClickRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, bool]:
    exists_b = (
        await db.execute(select(Broadcast.id).where(Broadcast.id == payload.broadcast_id))
    ).scalar_one_or_none()
    if exists_b is None:
        return {"ok": False}

    already = (
        await db.execute(
            select(BroadcastClick.broadcast_id).where(
                BroadcastClick.broadcast_id == payload.broadcast_id,
                BroadcastClick.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if already is not None:
        return {"ok": True}

    try:
        db.add(BroadcastClick(broadcast_id=payload.broadcast_id, user_id=user.id))
        await db.execute(
            update(Broadcast)
            .where(Broadcast.id == payload.broadcast_id)
            .values(clicks_count=Broadcast.clicks_count + 1)
        )
        await db.commit()
    except IntegrityError:
        await db.rollback()
    return {"ok": True}
