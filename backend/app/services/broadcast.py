import asyncio
import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.types import BufferedInputFile, InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import AutoBroadcastSlot, Broadcast, BroadcastMessage, User

logger = logging.getLogger(__name__)

BROADCAST_DELAY_SECONDS = 0.045
DEFAULT_SLOTS = ("08:00", "12:00", "18:00")


def _build_broadcast_keyboard(webapp_url: str, broadcast_id: int) -> InlineKeyboardMarkup | None:
    url = webapp_url.strip()
    if not url or not url.startswith("https://"):
        return None
    sep = "&" if "?" in url else "?"
    target = f"{url}{sep}b={broadcast_id}"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="☕ Открыть карту",
                    web_app=WebAppInfo(url=target),
                )
            ]
        ]
    )


async def ensure_default_slots(db: AsyncSession) -> list[AutoBroadcastSlot]:
    existing = (
        await db.execute(
            select(AutoBroadcastSlot).order_by(AutoBroadcastSlot.slot_time.asc())
        )
    ).scalars().all()
    existing_map = {s.slot_time: s for s in existing}
    added = False
    for slot_time in DEFAULT_SLOTS:
        if slot_time not in existing_map:
            slot = AutoBroadcastSlot(slot_time=slot_time, text="", is_enabled=False)
            db.add(slot)
            existing_map[slot_time] = slot
            added = True
    if added:
        await db.commit()
    return [existing_map[t] for t in DEFAULT_SLOTS]


async def _deliver_one(
    bot: Bot,
    telegram_id: int,
    text: str,
    photo_file_id: str | None,
    image_bytes: bytes | None,
    image_filename: str | None,
    reply_markup: InlineKeyboardMarkup | None,
) -> tuple[int, str | None]:
    """Deliver broadcast message and return (message_id, photo_file_id)."""
    if photo_file_id:
        msg = await bot.send_photo(
            chat_id=telegram_id,
            photo=photo_file_id,
            caption=text or None,
            reply_markup=reply_markup,
        )
        return msg.message_id, photo_file_id

    if image_bytes:
        photo = BufferedInputFile(image_bytes, filename=image_filename or "broadcast.jpg")
        msg = await bot.send_photo(
            chat_id=telegram_id,
            photo=photo,
            caption=text or None,
            reply_markup=reply_markup,
        )
        file_id = msg.photo[-1].file_id if msg.photo else None
        return msg.message_id, file_id

    msg = await bot.send_message(
        chat_id=telegram_id,
        text=text,
        reply_markup=reply_markup,
    )
    return msg.message_id, None


async def run_broadcast(
    bot: Bot | None,
    session_maker: async_sessionmaker[AsyncSession],
    broadcast_id: int,
    admin_telegram_id: int | None,
    text: str,
    image_bytes: bytes | None = None,
    image_filename: str | None = None,
    photo_file_id: str | None = None,
    webapp_url: str = "",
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
    cached_file_id: str | None = photo_file_id
    keyboard = _build_broadcast_keyboard(webapp_url, broadcast_id)

    for user_id, tg_id in rows:
        try:
            msg_id, file_id = await _deliver_one(
                bot, tg_id, text, cached_file_id, image_bytes, image_filename, keyboard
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
                    bot, tg_id, text, cached_file_id, image_bytes, image_filename, keyboard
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
                image_file_id=cached_file_id,
                status="sent",
            )
        )
        await db.commit()

    if admin_telegram_id is not None:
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
    webapp_url: str = "",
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

    keyboard = _build_broadcast_keyboard(webapp_url, broadcast_id)
    updated = 0
    for tg_id, msg_id in msgs:
        try:
            if has_image:
                await bot.edit_message_caption(
                    chat_id=tg_id,
                    message_id=msg_id,
                    caption=new_text or None,
                    reply_markup=keyboard,
                )
            else:
                await bot.edit_message_text(
                    chat_id=tg_id,
                    message_id=msg_id,
                    text=new_text,
                    reply_markup=keyboard,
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
                        reply_markup=keyboard,
                    )
                else:
                    await bot.edit_message_text(
                        chat_id=tg_id,
                        message_id=msg_id,
                        text=new_text,
                        reply_markup=keyboard,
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


async def check_and_run_due_auto_slots(
    bot: Bot | None,
    session_maker: async_sessionmaker[AsyncSession],
    tz: ZoneInfo,
    webapp_url: str = "",
    now_local: datetime | None = None,
) -> int:
    if bot is None:
        return 0

    current = now_local or datetime.now(tz)
    hhmm = current.strftime("%H:%M")
    today_str = current.strftime("%Y-%m-%d")

    if hhmm not in DEFAULT_SLOTS:
        return 0

    triggered = 0
    async with session_maker() as db:
        res = await db.execute(
            select(AutoBroadcastSlot)
            .where(
                AutoBroadcastSlot.slot_time == hhmm,
                AutoBroadcastSlot.is_enabled.is_(True),
            )
            .with_for_update()
        )
        slot = res.scalar_one_or_none()
        if slot is None or slot.last_sent_date == today_str:
            return 0
        if not slot.text.strip() and not slot.image_file_id:
            return 0

        slot.last_sent_date = today_str
        broadcast = Broadcast(
            admin_id=slot.updated_by,
            text=slot.text,
            has_image=bool(slot.image_file_id),
            image_file_id=slot.image_file_id,
            source_slot=slot.slot_time,
            status="sending",
        )
        db.add(broadcast)
        await db.commit()
        await db.refresh(broadcast)

        author_tg_id: int | None = None
        if slot.updated_by is not None:
            author_tg_id = (
                await db.execute(select(User.telegram_id).where(User.id == slot.updated_by))
            ).scalar_one_or_none()

        triggered = 1
        broadcast_id = broadcast.id
        slot_text = slot.text
        slot_file_id = slot.image_file_id

    await run_broadcast(
        bot=bot,
        session_maker=session_maker,
        broadcast_id=broadcast_id,
        admin_telegram_id=author_tg_id,
        text=slot_text,
        photo_file_id=slot_file_id,
        webapp_url=webapp_url,
    )
    return triggered


async def auto_slots_scheduler_loop(
    bot: Bot | None,
    session_maker: async_sessionmaker[AsyncSession],
    tz: ZoneInfo,
    webapp_url: str = "",
) -> None:
    logger.info("Auto-broadcast slots scheduler started (%s %s)", ", ".join(DEFAULT_SLOTS), tz)
    while True:
        try:
            await check_and_run_due_auto_slots(bot, session_maker, tz, webapp_url=webapp_url)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Error while checking auto-broadcast slots")
        await asyncio.sleep(30)
