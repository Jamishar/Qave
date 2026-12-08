from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.database import Base
from app.models import Transaction, User
from app.services.reminders import build_reminder_text, find_inactive_clients


@pytest_asyncio.fixture
async def db_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_maker() as session:
        yield session

    await engine.dispose()


@pytest.mark.asyncio
async def test_find_inactive_clients_filters(db_session: AsyncSession):
    now = datetime(2026, 12, 7, 7, 0, tzinfo=timezone.utc)
    barista = User(telegram_id=1, role="barista", barista_name="Аня")

    # 1. Подходит: 20 дней назад, 3 штампа
    eligible_stamps = User(telegram_id=10, role="client", stamps_count=3, free_coffees=0)
    # 2. Подходит: 15 дней назад, 0 штампов, но 1 бесплатный кофе
    eligible_free = User(telegram_id=11, role="client", stamps_count=0, free_coffees=1)
    # 3. Не подходит: был 5 дней назад
    too_recent = User(telegram_id=12, role="client", stamps_count=4, free_coffees=0)
    # 4. Не подходит: 1 штамп и 0 бесплатных
    low_motivation = User(telegram_id=13, role="client", stamps_count=1, free_coffees=0)
    # 5. Не подходит: недавно уже напоминали (10 дней назад)
    recently_reminded = User(
        telegram_id=14,
        role="client",
        stamps_count=3,
        free_coffees=0,
        last_reminder_at=now - timedelta(days=10),
    )
    # 6. Не подходит: заблокировал бота
    blocked = User(telegram_id=15, role="client", stamps_count=3, is_blocked=True)

    db_session.add_all(
        [barista, eligible_stamps, eligible_free, too_recent, low_motivation, recently_reminded, blocked]
    )
    await db_session.commit()

    db_session.add_all(
        [
            Transaction(client_id=eligible_stamps.id, barista_id=barista.id, action="stamp", created_at=now - timedelta(days=20)),
            Transaction(client_id=eligible_free.id, barista_id=barista.id, action="stamp", created_at=now - timedelta(days=15)),
            Transaction(client_id=too_recent.id, barista_id=barista.id, action="stamp", created_at=now - timedelta(days=5)),
            Transaction(client_id=low_motivation.id, barista_id=barista.id, action="stamp", created_at=now - timedelta(days=20)),
            Transaction(client_id=recently_reminded.id, barista_id=barista.id, action="stamp", created_at=now - timedelta(days=25)),
            Transaction(client_id=blocked.id, barista_id=barista.id, action="stamp", created_at=now - timedelta(days=20)),
        ]
    )
    await db_session.commit()

    found = await find_inactive_clients(db_session, now_utc=now)
    found_tg_ids = {u.telegram_id for u, _has_c in found}
    assert found_tg_ids == {10, 11}

    assert "подарочный кофе" in build_reminder_text(eligible_free, True)
    assert "3 из 7" in build_reminder_text(eligible_stamps, False)
