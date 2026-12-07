import asyncio
import csv
import io
import secrets
from datetime import datetime, timedelta, timezone

from aiogram.types import BufferedInputFile
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy import distinct, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.bot import get_bot
from app.config import Settings, get_settings
from app.database import async_session_maker, get_db
from app.models import InviteToken, Transaction, User
from app.schemas import (
    AdminStatsResponse,
    AdminUserItem,
    AdminUsersPageResponse,
    BaristaItem,
    BroadcastAcceptedResponse,
    InviteCreateRequest,
    InviteCreateResponse,
    UsersExportResponse,
)
from app.security import require_roles
from app.services.broadcast import run_broadcast

router = APIRouter(prefix="/api/admin", tags=["admin"])
admin_only = require_roles("admin")

MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB
_cached_bot_username: str | None = None
_background_tasks: set[asyncio.Task] = set()


async def _get_bot_username() -> str:
    global _cached_bot_username
    if _cached_bot_username:
        return _cached_bot_username
    bot = get_bot()
    if bot is None:
        return "your_bot"
    me = await bot.get_me()
    _cached_bot_username = me.username or "your_bot"
    return _cached_bot_username


@router.get("/stats", response_model=AdminStatsResponse)
async def get_stats(
    _admin: User = Depends(admin_only),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AdminStatsResponse:
    now_local = datetime.now(settings.tz)
    start_of_today_utc = now_local.replace(
        hour=0, minute=0, second=0, microsecond=0
    ).astimezone(timezone.utc)

    today_clients = (
        await db.execute(
            select(func.count(distinct(Transaction.client_id))).where(
                Transaction.created_at >= start_of_today_utc
            )
        )
    ).scalar_one()

    today_stamps = (
        await db.execute(
            select(func.count(Transaction.id)).where(
                Transaction.action == "stamp",
                Transaction.created_at >= start_of_today_utc,
            )
        )
    ).scalar_one()

    today_redeems = (
        await db.execute(
            select(func.count(Transaction.id)).where(
                Transaction.action == "redeem",
                Transaction.created_at >= start_of_today_utc,
            )
        )
    ).scalar_one()

    return AdminStatsResponse(
        today_clients=today_clients,
        today_stamps=today_stamps,
        today_redeems=today_redeems,
    )


@router.get("/users", response_model=AdminUsersPageResponse)
async def list_users(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _admin: User = Depends(admin_only),
    db: AsyncSession = Depends(get_db),
) -> AdminUsersPageResponse:
    total = (await db.execute(select(func.count(User.id)))).scalar_one()
    rows = (
        await db.execute(
            select(User).order_by(User.id.desc()).limit(limit).offset(offset)
        )
    ).scalars().all()

    return AdminUsersPageResponse(
        total=total,
        limit=limit,
        offset=offset,
        items=[
            AdminUserItem(
                id=u.id,
                telegram_id=u.telegram_id,
                role=u.role,
                barista_name=u.barista_name,
                stamps_count=u.stamps_count,
                free_coffees=u.free_coffees,
                is_blocked=u.is_blocked,
            )
            for u in rows
        ],
    )


@router.post("/users/export", response_model=UsersExportResponse)
async def export_users_csv(
    admin: User = Depends(admin_only),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> UsersExportResponse:
    bot = get_bot()
    if bot is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Бот не настроен — невозможно отправить файл",
        )

    rows = (await db.execute(select(User).order_by(User.id.asc()))).scalars().all()

    buf = io.StringIO()
    buf.write("\ufeff")  # UTF-8 BOM для корректного открытия кириллицы в Excel
    writer = csv.writer(buf)
    writer.writerow(
        ["id", "telegram_id", "role", "barista_name", "stamps_count", "free_coffees", "is_blocked"]
    )
    for u in rows:
        writer.writerow(
            [
                u.id,
                u.telegram_id,
                u.role,
                u.barista_name or "",
                u.stamps_count,
                u.free_coffees,
                "yes" if u.is_blocked else "no",
            ]
        )

    csv_bytes = buf.getvalue().encode("utf-8")
    date_str = datetime.now(settings.tz).strftime("%Y-%m-%d_%H-%M")
    filename = f"qave_users_{date_str}.csv"

    try:
        await bot.send_document(
            chat_id=admin.telegram_id,
            document=BufferedInputFile(csv_bytes, filename=filename),
            caption=f"Выгрузка базы пользователей ({len(rows)} записей)",
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Не удалось отправить файл в чат с ботом. Проверьте, что бот не заблокирован.",
        ) from exc

    return UsersExportResponse()


@router.get("/baristas", response_model=list[BaristaItem])
async def list_baristas(
    _admin: User = Depends(admin_only),
    db: AsyncSession = Depends(get_db),
) -> list[BaristaItem]:
    res = await db.execute(
        select(User).where(User.role == "barista").order_by(User.id.asc())
    )
    baristas = res.scalars().all()
    return [
        BaristaItem(id=b.id, telegram_id=b.telegram_id, barista_name=b.barista_name)
        for b in baristas
    ]


@router.post("/invite", response_model=InviteCreateResponse)
async def create_invite(
    payload: InviteCreateRequest,
    _admin: User = Depends(admin_only),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> InviteCreateResponse:
    barista_name = payload.barista_name.strip()
    if not barista_name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Укажите имя бармена",
        )

    token = secrets.token_urlsafe(24)
    expires_at = datetime.now(timezone.utc) + timedelta(hours=settings.invite_ttl_hours)

    invite = InviteToken(
        token=token,
        barista_name=barista_name,
        is_used=False,
        expires_at=expires_at,
    )
    db.add(invite)
    await db.commit()

    bot_username = await _get_bot_username()
    invite_url = f"https://t.me/{bot_username}?start=barista_{token}"

    return InviteCreateResponse(
        token=token,
        barista_name=barista_name,
        invite_url=invite_url,
        expires_at=expires_at,
    )


@router.delete("/baristas/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def demote_barista(
    user_id: int,
    _admin: User = Depends(admin_only),
    db: AsyncSession = Depends(get_db),
) -> None:
    res = await db.execute(select(User).where(User.id == user_id))
    user = res.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Пользователь не найден")
    if user.role == "admin":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Нельзя разжаловать администратора",
        )
    user.role = "client"
    user.barista_name = None
    await db.commit()


@router.post(
    "/broadcast",
    response_model=BroadcastAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def start_broadcast(
    text: str = Form(default=""),
    image: UploadFile | None = File(default=None),
    admin: User = Depends(admin_only),
) -> BroadcastAcceptedResponse:
    clean_text = text.strip()
    image_bytes: bytes | None = None
    image_filename: str | None = None

    if image is not None and image.filename:
        if image.content_type and not image.content_type.startswith("image/"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Можно загрузить только изображение",
            )
        image_bytes = await image.read()
        if len(image_bytes) > MAX_IMAGE_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="Размер изображения не должен превышать 5 МБ",
            )
        if len(image_bytes) == 0:
            image_bytes = None
        else:
            image_filename = image.filename

    if not clean_text and not image_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Введите текст рассылки или прикрепите изображение",
        )

    if image_bytes and len(clean_text) > 1024:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Подпись к изображению в Telegram не может быть длиннее 1024 символов",
        )

    if not image_bytes and len(clean_text) > 4096:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Текст сообщения в Telegram не может быть длиннее 4096 символов",
        )

    task = asyncio.create_task(
        run_broadcast(
            bot=get_bot(),
            session_maker=async_session_maker,
            admin_telegram_id=admin.telegram_id,
            text=clean_text,
            image_bytes=image_bytes,
            image_filename=image_filename,
        )
    )
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)

    return BroadcastAcceptedResponse()
