import asyncio
import logging

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.types import BufferedInputFile
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import Broadcast, BroadcastMessage, User

logger = logging.getLogger(__name__)

BROADCAST_DELAY_SECONDS = 0.045


async def _deliver_one(
    bot: Bot,
    telegram_id: int,
    text: str,
    photo_file_id: str | None,
    image_bytes: bytes | None,
    image_filename: str | None,
) -> tuple[int, str | None]:
    """Deliver broadcast message and return (message_id, photo_file_id)."""
    if photo_file_id:
        msg = await bot.send_photo(chat_id=telegram_id, photo=photo_file_id, caption=text or None)
        return msg.message_id, photo_file_id

    if image_bytes:
        photo = BufferedInputFile(image_bytes, filename=image_filename or "broadcast.jpg")
        msg = await bot.send_photo(chat_id=telegram_id, photo=photo, caption=text or None)
        file_id = msg.photo[-1].file_id if msg.photo else None
        return msg.message_id, file_id

    msg = await bot.send_message(chat_id=telegram_id, text=text)
    return msg.message_id, None


async def run_broadcast(
    bot: Bot | None,
    session_maker: async_sessionmaker[AsyncSession],
    broadcast_id: int,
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
    sent_messages: list[tuple[int, int]] = []
    cached_file_id: str | None = None

    for user_id, tg_id in rows:
        try:
            msg_id, file_id = await _deliver_one(
                bot, tg_id, text, cached_file_id, image_bytes, image_filename
            )
            if file_id and not cached_file_id:
                cached_file_id = file_id
                image_bytes = None
            sent_messages.append((tg_id, msg_id))
            delivered += 1
        except TelegramRetryAfter as exc:
            await asyncio.sleep(exc.retry_after + 0.1)
            try:
                msg_id, file_id = await _deliver_one(
                    bot, tg_id, text, cached_file_id, image_bytes, image_filename
                )
                if file_id and not cached_file_id:
                    cached_file_id = file_id
                    image_bytes = None
                sent_messages.append((tg_id, msg_id))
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

    async with session_maker() as db:
        if blocked_ids:
            await db.execute(
                update(User).where(User.id.in_(blocked_ids)).values(is_blocked=True)
            )
        if sent_messages:
            db.add_all(
                [
                    BroadcastMessage(
                        broadcast_id=broadcast_id,
                        telegram_id=tg_id,
                        message_id=msg_id,
                    )
                    for tg_id, msg_id in sent_messages
                ]
            )
        await db.execute(
            update(Broadcast)
            .where(Broadcast.id == broadcast_id)
            .values(
                delivered_count=delivered,
                blocked_count=len(blocked_ids),
                status="sent",
            )
        )
        await db.commit()

    report = (
        f"Рассылка #{broadcast_id} завершена.\n"
        f"Доставлено: <b>{delivered}</b>, заблокировали бота: <b>{len(blocked_ids)}</b>."
    )
    try:
        await bot.send_message(chat_id=admin_telegram_id, text=report)
    except Exception:
        logger.exception("Failed to send broadcast report to admin telegram_id=%s", admin_telegram_id)


async def edit_broadcast_messages(
    bot: Bot | None,
    session_maker: async_sessionmaker[AsyncSession],
    broadcast_id: int,
    has_image: bool,
    new_text: str,
    admin_telegram_id: int,
) -> None:
    if bot is None:
        return

    async with session_maker() as db:
        msgs = (
            await db.execute(
                select(BroadcastMessage.telegram_id, BroadcastMessage.message_id).where(
                    BroadcastMessage.broadcast_id == broadcast_id
                )
            )
        ).all()

    updated = 0
    for tg_id, msg_id in msgs:
        try:
            if has_image:
                await bot.edit_message_caption(
                    chat_id=tg_id,
                    message_id=msg_id,
                    caption=new_text or None,
                )
            else:
                await bot.edit_message_text(
                    chat_id=tg_id,
                    message_id=msg_id,
                    text=new_text,
                )
            updated += 1
        except TelegramRetryAfter as exc:
            await asyncio.sleep(exc.retry_after + 0.1)
            try:
                if has_image:
                    await bot.edit_message_caption(
                        chat_id=tg_id,
                        message_id=msg_id,
                        caption=new_text or None,
                    )
                else:
                    await bot.edit_message_text(
                        chat_id=tg_id,
                        message_id=msg_id,
                        text=new_text,
                    )
                updated += 1
            except Exception:
                logger.warning("Edit retry failed for tg_id=%s msg_id=%s", tg_id, msg_id)
        except (TelegramBadRequest, TelegramForbiddenError):
            pass
        except Exception:
            logger.exception("Edit failed for tg_id=%s msg_id=%s", tg_id, msg_id)

        await asyncio.sleep(BROADCAST_DELAY_SECONDS)

    try:
        await bot.send_message(
            chat_id=admin_telegram_id,
            text=f"Рассылка #{broadcast_id} изменена.\nОбновлено в чатах: <b>{updated}</b> из <b>{len(msgs)}</b>.",
        )
    except Exception:
        logger.exception("Failed to send edit report to admin telegram_id=%s", admin_telegram_id)


async def delete_broadcast_messages(
    bot: Bot | None,
    session_maker: async_sessionmaker[AsyncSession],
    broadcast_id: int,
    admin_telegram_id: int,
) -> None:
    async with session_maker() as db:
        msgs = (
            await db.execute(
                select(BroadcastMessage.telegram_id, BroadcastMessage.message_id).where(
                    BroadcastMessage.broadcast_id == broadcast_id
                )
            )
        ).all()

    deleted = 0
    if bot is not None:
        for tg_id, msg_id in msgs:
            try:
                await bot.delete_message(chat_id=tg_id, message_id=msg_id)
                deleted += 1
            except TelegramRetryAfter as exc:
                await asyncio.sleep(exc.retry_after + 0.1)
                try:
                    await bot.delete_message(chat_id=tg_id, message_id=msg_id)
                    deleted += 1
                except Exception:
                    pass
            except (TelegramBadRequest, TelegramForbiddenError):
                pass
            except Exception:
                logger.exception("Delete failed for tg_id=%s msg_id=%s", tg_id, msg_id)

            await asyncio.sleep(BROADCAST_DELAY_SECONDS)

    async with session_maker() as db:
        await db.execute(delete(Broadcast).where(Broadcast.id == broadcast_id))
        await db.commit()

    if bot is not None:
        try:
            await bot.send_message(
                chat_id=admin_telegram_id,
                text=f"Рассылка #{broadcast_id} удалена.\nУдалено в чатах: <b>{deleted}</b> из <b>{len(msgs)}</b>.",
            )
        except Exception:
            logger.exception("Failed to send delete report to admin telegram_id=%s", admin_telegram_id)
