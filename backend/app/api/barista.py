from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.bot import get_bot
from app.database import async_session_maker, get_db
from app.models import User
from app.schemas import ActionResultResponse, ScannedClientResponse, TokenRequest
from app.security import require_roles
from app.services.loyalty import apply_stamp, redeem_free_coffee, scan_qr_token
from app.services.notifications import notify_free_coffee_redeemed, notify_stamp_added

router = APIRouter(prefix="/api/barista", tags=["barista"])
barista_or_admin = require_roles("barista", "manager", "admin")


@router.post("/scan", response_model=ScannedClientResponse)
async def scan_qr(
    payload: TokenRequest,
    _barista: User = Depends(barista_or_admin),
    db: AsyncSession = Depends(get_db),
) -> ScannedClientResponse:
    client = await scan_qr_token(db, payload.token)
    return ScannedClientResponse(
        client_id=client.id,
        telegram_id=client.telegram_id,
        stamps_count=client.stamps_count,
        free_coffees=client.free_coffees,
    )


@router.post("/stamp", response_model=ActionResultResponse)
async def stamp_client(
    payload: TokenRequest,
    barista: User = Depends(barista_or_admin),
    db: AsyncSession = Depends(get_db),
) -> ActionResultResponse:
    client, earned_free_coffee = await apply_stamp(db, payload.token, barista)
    await notify_stamp_added(
        bot=get_bot(),
        session_maker=async_session_maker,
        user_id=client.id,
        telegram_id=client.telegram_id,
        stamps_count=client.stamps_count,
        earned_free_coffee=earned_free_coffee,
    )
    return ActionResultResponse(
        action="stamp",
        client_id=client.id,
        stamps_count=client.stamps_count,
        free_coffees=client.free_coffees,
        earned_free_coffee=earned_free_coffee,
    )


@router.post("/redeem", response_model=ActionResultResponse)
async def redeem_client(
    payload: TokenRequest,
    barista: User = Depends(barista_or_admin),
    db: AsyncSession = Depends(get_db),
) -> ActionResultResponse:
    client = await redeem_free_coffee(db, payload.token, barista)
    await notify_free_coffee_redeemed(
        bot=get_bot(),
        session_maker=async_session_maker,
        user_id=client.id,
        telegram_id=client.telegram_id,
        free_coffees_left=client.free_coffees,
    )
    return ActionResultResponse(
        action="redeem",
        client_id=client.id,
        stamps_count=client.stamps_count,
        free_coffees=client.free_coffees,
        earned_free_coffee=False,
    )
