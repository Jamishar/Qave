from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.database import get_db
from app.models import User
from app.schemas import QRTokenResponse, UserProfileResponse
from app.security import get_current_user
from app.services.loyalty import issue_qr_token

router = APIRouter(prefix="/api", tags=["client"])


@router.get("/me", response_model=UserProfileResponse)
async def get_me(
    user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> UserProfileResponse:
    return UserProfileResponse(
        id=user.id,
        telegram_id=user.telegram_id,
        role=user.role,  # type: ignore[arg-type]
        barista_name=user.barista_name,
        stamps_count=user.stamps_count,
        free_coffees=user.free_coffees,
        coffee_shop_name=settings.coffee_shop_name,
    )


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
