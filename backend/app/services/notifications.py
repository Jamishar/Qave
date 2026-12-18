import logging

from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import RewardTier, User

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


def _stamp_word(n: int) -> str:
    if n % 10 == 1 and n % 100 != 11:
        return "штамп"
    if 2 <= (n % 10) <= 4 and not (12 <= (n % 100) <= 14):
        return "штампа"
    return "штампов"


async def notify_stamp_added(
    bot: Bot | None,
    session_maker: async_sessionmaker[AsyncSession],
    user_id: int,
    telegram_id: int,
    stamps_count: int,
    earned_tier: RewardTier | None,
    count: int = 1,
) -> None:
    word = _stamp_word(count)
    if earned_tier is not None:
        text = (
            f"+{count} {word}! 🎉 Вы собрали 6 из 6 и получили подарочный купон — "
            f"<b>Уровень {earned_tier.tier} ({earned_tier.title})</b>!\n"
            f"Доступно в подарок: {earned_tier.drinks_description}.\n"
            "Покажите QR бариста, чтобы забрать напиток."
        )
    else:
        text = f"+{count} {word}! ☕ Сейчас у тебя {stamps_count} из 6."
    await _send_safe(bot, session_maker, user_id, telegram_id, text)


async def notify_coupon_redeemed(
    bot: Bot | None,
    session_maker: async_sessionmaker[AsyncSession],
    user_id: int,
    telegram_id: int,
    tier_info: RewardTier,
    remaining_coupons: int,
) -> None:
    if remaining_coupons > 0:
        text = (
            f"Подарочный купон ({tier_info.title}) списан! ☕ Приятного кофепития.\n"
            f"Осталось активных купонов: {remaining_coupons}."
        )
    else:
        text = f"Подарочный купон ({tier_info.title}) списан! ☕ Приятного кофепития."
    await _send_safe(bot, session_maker, user_id, telegram_id, text)
