from datetime import datetime, timezone

from aiogram import Router
from aiogram.filters import CommandObject, CommandStart
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message, WebAppInfo
from sqlalchemy import select

from app.config import get_settings
from app.database import async_session_maker
from app.models import InviteToken, User

router = Router()


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _trim(value: str | None, limit: int) -> str | None:
    if not value:
        return None
    return value.strip()[:limit] or None


def _build_webapp_keyboard(webapp_url: str) -> InlineKeyboardMarkup | None:
    url = webapp_url.strip()
    if not url or not url.startswith("https://"):
        return None
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="☕ Открыть карту",
                    web_app=WebAppInfo(url=url),
                )
            ]
        ]
    )


@router.message(CommandStart())
async def cmd_start(message: Message, command: CommandObject) -> None:
    if message.from_user is None:
        return

    settings = get_settings()
    tg_user = message.from_user
    telegram_id = tg_user.id
    payload = (command.args or "").strip()

    invite_status: str | None = None
    assigned_role: str | None = None
    assigned_name: str | None = None

    first_name = _trim(tg_user.first_name, 128)
    last_name = _trim(tg_user.last_name, 128)
    username = _trim(tg_user.username, 64)

    async with async_session_maker() as db:
        result = await db.execute(select(User).where(User.telegram_id == telegram_id))
        user = result.scalar_one_or_none()
        is_env_admin = telegram_id in settings.admin_ids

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
            await db.flush()
        else:
            user.is_blocked = False
            user.first_name = first_name
            user.last_name = last_name
            user.username = username
            if is_env_admin and user.role != "admin":
                user.role = "admin"

        invite_token_str: str | None = None
        if payload.startswith("barista_"):
            invite_token_str = payload.removeprefix("barista_").strip()
        elif payload.startswith("manager_"):
            invite_token_str = payload.removeprefix("manager_").strip()
        elif payload.startswith("director_"):
            invite_token_str = payload.removeprefix("director_").strip()
        elif payload.startswith("admin_"):
            invite_token_str = payload.removeprefix("admin_").strip()

        if invite_token_str:
            inv_res = await db.execute(
                select(InviteToken).where(InviteToken.token == invite_token_str).with_for_update()
            )
            invite = inv_res.scalar_one_or_none()
            now_utc = datetime.now(timezone.utc)

            if invite is None or invite.is_used or _as_utc(invite.expires_at) <= now_utc:
                invite_status = "invalid"
            else:
                invite.is_used = True
                if invite.role == "admin":
                    user.role = "admin"
                    assigned_role = "admin"
                elif invite.role == "director":
                    if user.role != "admin":
                        user.role = "director"
                    assigned_role = "director"
                elif invite.role == "manager":
                    if user.role not in ("admin", "director"):
                        user.role = "manager"
                    assigned_role = "manager"
                else:
                    if user.role not in ("admin", "director"):
                        user.role = "barista"
                    assigned_role = "barista"
                user.barista_name = invite.barista_name
                assigned_name = invite.barista_name
                invite_status = "activated"

        await db.commit()

    keyboard = _build_webapp_keyboard(settings.webapp_url)

    if invite_status == "activated" and assigned_role == "admin":
        text = (
            f"Добро пожаловать в команду <b>{settings.coffee_shop_name}</b>, {assigned_name}!\n\n"
            "Тебе выданы права <b>администратора</b>. Открой приложение — доступны отчёты, база, персонал и рассылки."
        )
    elif invite_status == "activated" and assigned_role == "director":
        text = (
            f"Добро пожаловать в команду <b>{settings.coffee_shop_name}</b>, {assigned_name}!\n\n"
            "Тебе выданы права <b>директора</b>. Открой приложение — доступны отчёты, база, рассылки, менеджеры, бармены и сканер."
        )
    elif invite_status == "activated" and assigned_role == "manager":
        text = (
            f"Добро пожаловать в команду <b>{settings.coffee_shop_name}</b>, {assigned_name}!\n\n"
            "Тебе выданы права <b>менеджера</b>. Открой приложение — доступны смена, бармены, рассылки и сканер."
        )
    elif invite_status == "activated":
        text = (
            f"Добро пожаловать в команду <b>{settings.coffee_shop_name}</b>, {assigned_name}!\n\n"
            "Тебе выданы права <b>бармена</b>. Открой приложение, чтобы сканировать QR-коды клиентов."
        )
    elif invite_status == "invalid":
        text = (
            "Эта ссылка-приглашение недействительна или уже использована.\n"
            "Попроси администратора создать новую ссылку.\n\n"
            "А свою карту лояльности можно открыть по кнопке ниже."
        )
    else:
        text = (
            f"Привет! Это карта лояльности <b>{settings.coffee_shop_name}</b> ☕\n\n"
            "Собирай <b>7 штампов</b> за кофе — и <b>8-й напиток будет в подарок</b>.\n"
            "Нажми кнопку ниже, чтобы открыть свою карту и показать QR бармену."
        )

    await message.answer(text, reply_markup=keyboard)
