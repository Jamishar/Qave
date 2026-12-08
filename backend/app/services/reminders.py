import asyncio
import logging
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
from sqlalchemy import exists, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import RewardCoupon, Transaction, User

logger = logging.getLogger(__name__)

INACTIVE_DAYS = 14
REMINDER_COOLDOWN_DAYS = 30
REMINDER_HOUR_LOCAL = 12
SEND_DELAY_SECONDS = 0.045


async def find_inactive_clients(
    db: AsyncSession,
    now_utc: datetime | None = None,
) -> list[tuple[User, bool]]:
    """Select clients eligible for 'long time no see' reminder and whether they have an active coupon."""
    now = now_utc or datetime.now(timezone.utc)
    visit_cutoff = now - timedelta(days=INACTIVE_DAYS)
    cooldown_cutoff = now - timedelta(days=REMINDER_COOLDOWN_DAYS)

    last_visit_subq = (
        select(
            Transaction.client_id.label("client_id"),
            func.max(Transaction.created_at).label("last_visit"),
        )
        .group_by(Transaction.client_id)
        .subquery()
    )

    has_active_coupon = exists(
        select(1).where(
            RewardCoupon.user_id == User.id,
            RewardCoupon.is_used.is_(False),
        )
    )

    stmt = (
        select(User, has_active_coupon.label("has_coupon"))
        .join(last_visit_subq, User.id == last_visit_subq.c.client_id)
        .where(
            User.role == "client",
            User.is_blocked.is_(False),
            last_visit_subq.c.last_visit <= visit_cutoff,
            or_(User.stamps_count >= 2, User.free_coffees > 0, has_active_coupon),
            or_(User.last_reminder_at.is_(None), User.last_reminder_at < cooldown_cutoff),
        )
    )

    rows = (await db.execute(stmt)).all()
    return [(user, bool(has_coupon or user.free_coffees > 0)) for user, has_coupon in rows]


def build_reminder_text(user: User, has_coupon: bool) -> str:
    if has_coupon:
        return "Привет! В Qave тебя ждёт подарочный кофе — заглядывай, покажи QR бариста!"
    return (
        f"Давно не виделись! У тебя уже {user.stamps_count} из 7 штампов — "
        "осталось совсем чуть-чуть до подарочного кофе."
    )


async def send_inactive_reminders(
    bot: Bot | None,
    session_maker: async_sessionmaker[AsyncSession],
    now_utc: datetime | None = None,
) -> tuple[int, int]:
    if bot is None:
        return 0, 0

    now = now_utc or datetime.now(timezone.utc)
    async with session_maker() as db:
        clients = await find_inactive_clients(db, now_utc=now)

    if not clients:
        return 0, 0

    sent_ids: list[int] = []
    blocked_ids: list[int] = []

    for client, has_coupon in clients:
        text = build_reminder_text(client, has_coupon)
        try:
            await bot.send_message(chat_id=client.telegram_id, text=text)
            sent_ids.append(client.id)
        except TelegramRetryAfter as exc:
            await asyncio.sleep(exc.retry_after + 0.1)
            try:
                await bot.send_message(chat_id=client.telegram_id, text=text)
                sent_ids.append(client.id)
            except TelegramForbiddenError:
                blocked_ids.append(client.id)
            except Exception:
                logger.exception("Reminder retry failed for telegram_id=%s", client.telegram_id)
        except TelegramForbiddenError:
            blocked_ids.append(client.id)
        except Exception:
            logger.exception("Reminder failed for telegram_id=%s", client.telegram_id)

        await asyncio.sleep(SEND_DELAY_SECONDS)

    if sent_ids or blocked_ids:
        async with session_maker() as db:
            if sent_ids:
                await db.execute(
                    update(User)
                    .where(User.id.in_(sent_ids))
                    .values(last_reminder_at=now)
                )
            if blocked_ids:
                await db.execute(
                    update(User)
                    .where(User.id.in_(blocked_ids))
                    .values(is_blocked=True)
                )
            await db.commit()

    logger.info(
        "Inactive reminders finished: sent=%s, blocked=%s",
        len(sent_ids),
        len(blocked_ids),
    )
    return len(sent_ids), len(blocked_ids)


def _seconds_until_next_run(tz: ZoneInfo) -> float:
    now_local = datetime.now(tz)
    target = now_local.replace(
        hour=REMINDER_HOUR_LOCAL, minute=0, second=0, microsecond=0
    )
    if target <= now_local:
        target += timedelta(days=1)
    return max(1.0, (target - now_local).total_seconds())


async def reminder_scheduler_loop(
    bot: Bot | None,
    session_maker: async_sessionmaker[AsyncSession],
    tz: ZoneInfo,
) -> None:
    logger.info("Reminder scheduler started (daily at %02d:00 %s)", REMINDER_HOUR_LOCAL, tz)
    while True:
        wait_seconds = _seconds_until_next_run(tz)
        await asyncio.sleep(wait_seconds)
        try:
            await send_inactive_reminders(bot, session_maker)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Error while running daily inactive reminders")
