import logging

from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import User

logger = logging.getLogger(__name__)


async def _send_safe(
    bot: Bot | None,
    session_maker: async_sessionmaker[AsyncSession],
    user_id: int,
    telegram_id: int,
    text: str,
) -> None:
    if bot is None:
        return
    try:
        await bot.send_message(chat_id=telegram_id, text=text)
    except TelegramForbiddenError:
        async with session_maker() as db:
            await db.execute(update(User).where(User.id == user_id).values(is_blocked=True))
            await db.commit()
    except Exception:
        logger.exception("Failed to send notification to telegram_id=%s", telegram_id)


async def notify_stamp_added(
    bot: Bot | None,
    session_maker: async_sessionmaker[AsyncSession],
    user_id: int,
    telegram_id: int,
    stamps_count: int,
    earned_free_coffee: bool,
) -> None:
    if earned_free_coffee:
        text = "+1 штамп! 🎉 У тебя накопился бесплатный кофе — покажи QR бармену, чтобы забрать."
    else:
        text = f"+1 штамп! ☕ Сейчас у тебя {stamps_count} из 5."
    await _send_safe(bot, session_maker, user_id, telegram_id, text)


async def notify_free_coffee_redeemed(
    bot: Bot | None,
    session_maker: async_sessionmaker[AsyncSession],
    user_id: int,
    telegram_id: int,
    free_coffees_left: int,
) -> None:
    if free_coffees_left > 0:
        text = f"Бесплатный кофе списан! ☕ Приятного кофепития. Осталось бесплатных кофе: {free_coffees_left}."
    else:
        text = "Бесплатный кофе списан! ☕ Приятного кофепития."
    await _send_safe(bot, session_maker, user_id, telegram_id, text)
