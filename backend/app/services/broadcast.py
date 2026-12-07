import asyncio
import logging

from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
from aiogram.types import BufferedInputFile
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import User

logger = logging.getLogger(__name__)

BROADCAST_DELAY_SECONDS = 0.045


async def _deliver_one(
    bot: Bot,
    telegram_id: int,
    text: str,
    photo_file_id: str | None,
    image_bytes: bytes | None,
    image_filename: str | None,
) -> str | None:
    """Deliver broadcast message and return Telegram photo file_id if uploaded."""
    if photo_file_id:
        await bot.send_photo(chat_id=telegram_id, photo=photo_file_id, caption=text or None)
        return photo_file_id

    if image_bytes:
        photo = BufferedInputFile(image_bytes, filename=image_filename or "broadcast.jpg")
        msg = await bot.send_photo(chat_id=telegram_id, photo=photo, caption=text or None)
        if msg.photo:
            return msg.photo[-1].file_id
        return None

    await bot.send_message(chat_id=telegram_id, text=text)
    return None


async def run_broadcast(
    bot: Bot | None,
    session_maker: async_sessionmaker[AsyncSession],
    admin_telegram_id: int,
    text: str,
    image_bytes: bytes | None = None,
    image_filename: str | None = None,
) -> None:
    if bot is None:
        logger.warning("Broadcast skipped: BOT_TOKEN is not configured")
        return

    async with session_maker() as db:
        rows = (
            await db.execute(
                select(User.id, User.telegram_id).where(User.is_blocked.is_(False))
            )
        ).all()

    delivered = 0
    blocked_ids: list[int] = []
    cached_file_id: str | None = None

    for user_id, tg_id in rows:
        try:
            file_id = await _deliver_one(
                bot, tg_id, text, cached_file_id, image_bytes, image_filename
            )
            if file_id and not cached_file_id:
                cached_file_id = file_id
                image_bytes = None  # Освобождаем буфер из RAM после первой загрузки
            delivered += 1
        except TelegramRetryAfter as exc:
            await asyncio.sleep(exc.retry_after + 0.1)
            try:
                file_id = await _deliver_one(
                    bot, tg_id, text, cached_file_id, image_bytes, image_filename
                )
                if file_id and not cached_file_id:
                    cached_file_id = file_id
                    image_bytes = None
                delivered += 1
            except TelegramForbiddenError:
                blocked_ids.append(user_id)
            except Exception:
                logger.exception("Broadcast retry failed for telegram_id=%s", tg_id)
        except TelegramForbiddenError:
            blocked_ids.append(user_id)
        except Exception:
            logger.exception("Broadcast failed for telegram_id=%s", tg_id)

        await asyncio.sleep(BROADCAST_DELAY_SECONDS)

    if blocked_ids:
        async with session_maker() as db:
            await db.execute(
                update(User).where(User.id.in_(blocked_ids)).values(is_blocked=True)
            )
            await db.commit()

    report = (
        f"Рассылка завершена.\n"
        f"Доставлено: <b>{delivered}</b>, заблокировали бота: <b>{len(blocked_ids)}</b>."
    )
    try:
        await bot.send_message(chat_id=admin_telegram_id, text=report)
    except Exception:
        logger.exception("Failed to send broadcast report to admin telegram_id=%s", admin_telegram_id)
