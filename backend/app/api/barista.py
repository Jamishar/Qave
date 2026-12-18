from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.bot import get_bot
from app.config import Settings, get_settings
from app.database import async_session_maker, get_db
from app.models import User
from app.schemas import (
    ActionResultResponse,
    CouponItem,
    RedeemRequest,
    RewardTierItem,
    ScannedClientResponse,
    StampRequest,
    TokenRequest,
)
from app.security import require_roles
from app.services.loyalty import (
    STAMPS_TARGET,
    apply_stamp,
    ensure_shift_open_db,
    get_active_coupons,
    redeem_coupon,
    scan_qr_token,
    sync_quarter_spend,
)
from app.services.notifications import notify_coupon_redeemed, notify_stamp_added

router = APIRouter(prefix="/api/barista", tags=["barista"])
barista_or_admin = require_roles("barista", "manager", "director", "admin")


@router.post("/scan", response_model=ScannedClientResponse)
async def scan_qr(
    payload: TokenRequest,
    _barista: User = Depends(barista_or_admin),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ScannedClientResponse:
    await ensure_shift_open_db(db)
    client = await scan_qr_token(db, payload.token)
    if sync_quarter_spend(client, settings.tz):
        await db.commit()
        await db.refresh(client)
    active_coupons = await get_active_coupons(db, client.id)
    return ScannedClientResponse(
        client_id=client.id,
        telegram_id=client.telegram_id,
        stamps_count=client.stamps_count,
        stamps_target=STAMPS_TARGET,
        current_cycle_spent_uzs=client.current_cycle_spent_uzs,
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
    )


@router.post("/stamp", response_model=ActionResultResponse)
async def stamp_client(
    payload: StampRequest,
    barista: User = Depends(barista_or_admin),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ActionResultResponse:
    await ensure_shift_open_db(db)
    client, earned_tier = await apply_stamp(
        db,
        payload.token,
        barista,
        payload.amount_uzs,
        count=payload.count,
        tz=settings.tz,
    )
    await notify_stamp_added(
        bot=get_bot(),
        session_maker=async_session_maker,
        user_id=client.id,
        telegram_id=client.telegram_id,
        stamps_count=client.stamps_count,
        earned_tier=earned_tier,
        count=payload.count,
    )
    return ActionResultResponse(
        action="stamp",
        client_id=client.id,
        stamps_count=client.stamps_count,
        stamps_added=payload.count,
        current_cycle_spent_uzs=client.current_cycle_spent_uzs,
        free_coffees=client.free_coffees,
        earned_free_coffee=earned_tier is not None,
        earned_tier=(
            RewardTierItem(
                tier=earned_tier.tier,
                min_spent_uzs=earned_tier.min_spent_uzs,
                title=earned_tier.title,
                drinks_description=earned_tier.drinks_description,
            )
            if earned_tier is not None
            else None
        ),
    )


@router.post("/redeem", response_model=ActionResultResponse)
async def redeem_client(
    payload: RedeemRequest,
    barista: User = Depends(barista_or_admin),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ActionResultResponse:
    await ensure_shift_open_db(db)
    client, tier_info, remaining = await redeem_coupon(db, payload.token, barista, payload.coupon_id)
    await notify_coupon_redeemed(
        bot=get_bot(),
        session_maker=async_session_maker,
        user_id=client.id,
        telegram_id=client.telegram_id,
        tier_info=tier_info,
        remaining_coupons=remaining,
    )
    return ActionResultResponse(
        action="redeem",
        client_id=client.id,
        stamps_count=client.stamps_count,
        current_cycle_spent_uzs=client.current_cycle_spent_uzs,
        free_coffees=remaining,
        earned_free_coffee=False,
    )
