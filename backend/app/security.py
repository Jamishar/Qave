import hashlib
import hmac
import json
import time
from collections.abc import Callable
from urllib.parse import parse_qsl

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.database import get_db
from app.models import User


class InitDataError(ValueError):
    pass


def validate_init_data(
    init_data: str,
    bot_token: str,
    max_age_seconds: int = 86400,
    now_ts: int | None = None,
) -> dict:
    """Validate Telegram WebApp initData using HMAC-SHA256."""
    if not init_data or not bot_token:
        raise InitDataError("Missing initData or bot token")

    pairs = dict(parse_qsl(init_data, keep_blank_values=True))
    received_hash = pairs.pop("hash", None)
    if not received_hash:
        raise InitDataError("Missing hash in initData")

    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret_key = hmac.new(b"WebAppData", bot_token.encode("utf-8"), hashlib.sha256).digest()
    expected_hash = hmac.new(secret_key, data_check_string.encode("utf-8"), hashlib.sha256).hexdigest()

    if not hmac.compare_digest(expected_hash, received_hash):
        raise InitDataError("Invalid initData signature")

    auth_date_raw = pairs.get("auth_date")
    if not auth_date_raw or not auth_date_raw.isdigit():
        raise InitDataError("Invalid auth_date")

    current_ts = int(time.time()) if now_ts is None else now_ts
    auth_date = int(auth_date_raw)
    if current_ts - auth_date > max_age_seconds:
        raise InitDataError("initData expired")
    if auth_date - current_ts > 300:
        raise InitDataError("initData auth_date is in the future")

    user_raw = pairs.get("user")
    if not user_raw:
        raise InitDataError("Missing user in initData")

    try:
        user_data = json.loads(user_raw)
    except json.JSONDecodeError as exc:
        raise InitDataError("Malformed user JSON in initData") from exc

    if not isinstance(user_data, dict) or not isinstance(user_data.get("id"), int):
        raise InitDataError("Missing user.id in initData")

    return user_data


def _trim(value: object, limit: int) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    return cleaned[:limit] if cleaned else None


async def _get_or_create_user(
    db: AsyncSession,
    telegram_id: int,
    settings: Settings,
    tg_user: dict | None = None,
) -> User:
    result = await db.execute(select(User).where(User.telegram_id == telegram_id))
    user = result.scalar_one_or_none()
    is_env_admin = telegram_id in settings.admin_ids

    first_name = _trim(tg_user.get("first_name"), 128) if tg_user else None
    last_name = _trim(tg_user.get("last_name"), 128) if tg_user else None
    username = _trim(tg_user.get("username"), 64) if tg_user else None

    if user is None:
        user = User(
            telegram_id=telegram_id,
            first_name=first_name,
            last_name=last_name,
            username=username,
            role="admin" if is_env_admin else "client",
            is_blocked=False,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
        return user

    changed = False
    if is_env_admin and user.role != "admin":
        user.role = "admin"
        changed = True
    if tg_user is not None:
        if user.first_name != first_name:
            user.first_name = first_name
            changed = True
        if user.last_name != last_name:
            user.last_name = last_name
            changed = True
        if user.username != username:
            user.username = username
            changed = True
    if changed:
        await db.commit()
        await db.refresh(user)

    return user


async def get_current_user(
    x_telegram_init_data: str | None = Header(default=None, alias="X-Telegram-Init-Data"),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    if not x_telegram_init_data:
        if settings.dev_mode and settings.dev_telegram_id:
            return await _get_or_create_user(db, settings.dev_telegram_id, settings)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Отсутствует заголовок X-Telegram-Init-Data",
        )

    try:
        tg_user = validate_init_data(
            init_data=x_telegram_init_data,
            bot_token=settings.bot_token,
            max_age_seconds=settings.init_data_max_age_seconds,
        )
    except InitDataError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Невалидный initData: {exc}",
        ) from exc

    return await _get_or_create_user(db, int(tg_user["id"]), settings, tg_user=tg_user)


def require_roles(*allowed_roles: str) -> Callable:
    async def _dependency(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Недостаточно прав для этого действия",
            )
        return user

    return _dependency
