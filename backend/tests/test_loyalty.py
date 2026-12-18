from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.database import Base
from app.models import QRToken, RewardTier, Transaction, User
from app.services.loyalty import (
    apply_stamp,
    ensure_default_tiers,
    ensure_shift_open_db,
    get_active_coupons,
    get_quarter_key,
    get_shift_state,
    is_shift_open_db,
    issue_qr_token,
    redeem_coupon,
    scan_qr_token,
    sync_quarter_spend,
)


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
async def test_stamp_cycle_6_quarterly_spend_and_redeem(db_session: AsyncSession):
    tz = ZoneInfo("Asia/Tashkent")
    q4_time = datetime(2026, 12, 14, 10, 0, tzinfo=timezone.utc)

    client = User(telegram_id=101, role="client")
    barista = User(telegram_id=202, role="barista", barista_name="Аня")
    db_session.add_all([client, barista])
    await db_session.commit()
    await db_session.refresh(client)
    await db_session.refresh(barista)

    # Первые 5 штампов по 35 000 сум = 175 000 сум
    for expected in range(1, 6):
        qr = await issue_qr_token(db_session, client, ttl_seconds=90)
        scanned = await scan_qr_token(db_session, qr.token)
        assert scanned.id == client.id

        updated, earned_tier = await apply_stamp(
            db_session, qr.token, barista, amount_uzs=35_000, tz=tz, now_utc=q4_time
        )
        assert updated.stamps_count == expected
        assert updated.current_cycle_spent_uzs == expected * 35_000
        assert updated.spent_quarter_key == "2026-Q4"
        assert earned_tier is None

    # 6-й штамп на 35 000 сум -> итого 210 000 сум -> Уровень 2 (Классика, >= 180 000)
    # Важно: stamps_count сбрасывается в 0, а current_cycle_spent_uzs остаётся 210 000!
    qr6 = await issue_qr_token(db_session, client, ttl_seconds=90)
    updated, earned_tier = await apply_stamp(
        db_session, qr6.token, barista, amount_uzs=35_000, tz=tz, now_utc=q4_time
    )
    assert updated.stamps_count == 0
    assert updated.current_cycle_spent_uzs == 210_000
    assert earned_tier is not None
    assert earned_tier.tier == 2

    coupons = await get_active_coupons(db_session, client.id)
    assert len(coupons) == 1
    coupon_id = coupons[0][0].id

    # Повторное использование того же QR -> 409
    with pytest.raises(HTTPException) as exc_info:
        await apply_stamp(db_session, qr6.token, barista, amount_uzs=35_000, tz=tz, now_utc=q4_time)
    assert exc_info.value.status_code == 409

    # Второй цикл в том же квартале: ещё 6 штампов по 50 000 сум = +300 000 -> итого 510 000 -> Уровень 4 (Премиум)
    for _ in range(5):
        qr = await issue_qr_token(db_session, client, ttl_seconds=90)
        updated, earned_tier = await apply_stamp(
            db_session, qr.token, barista, amount_uzs=50_000, tz=tz, now_utc=q4_time
        )
        assert earned_tier is None

    qr12 = await issue_qr_token(db_session, client, ttl_seconds=90)
    updated, earned_tier = await apply_stamp(
        db_session, qr12.token, barista, amount_uzs=50_000, tz=tz, now_utc=q4_time
    )
    assert updated.stamps_count == 0
    assert updated.current_cycle_spent_uzs == 510_000
    assert earned_tier is not None
    assert earned_tier.tier == 4
    assert earned_tier.title == "Премиум"

    # Наступает новый квартал: 1 января 2027 00:05 по Ташкенту (= 31 дек 19:05 UTC)
    q1_2027 = datetime(2026, 12, 31, 19, 5, tzinfo=timezone.utc)
    assert get_quarter_key(tz, now_utc=q1_2027) == "2027-Q1"
    changed = sync_quarter_spend(updated, tz, now_utc=q1_2027)
    assert changed is True
    assert updated.current_cycle_spent_uzs == 0
    assert updated.spent_quarter_key == "2027-Q1"
    await db_session.commit()

    # Неиспользованные купоны (2 шт.) НЕ сгорают при смене квартала!
    coupons_after = await get_active_coupons(db_session, client.id)
    assert len(coupons_after) == 2

    # Списание первого купона в новом квартале работает
    qr_redeem = await issue_qr_token(db_session, client, ttl_seconds=90)
    redeemed, tier_info, remaining = await redeem_coupon(db_session, qr_redeem.token, barista, coupon_id)
    assert tier_info.tier == 2
    assert remaining == 1
    assert redeemed.free_coffees == 1

    # Повторное списание того же купона -> 400
    qr_again = await issue_qr_token(db_session, client, ttl_seconds=90)
    with pytest.raises(HTTPException) as exc_info:
        await redeem_coupon(db_session, qr_again.token, barista, coupon_id)
    assert exc_info.value.status_code == 400

    txs = (await db_session.execute(select(Transaction))).scalars().all()
    assert len(txs) == 13
    assert sum(t.amount_uzs for t in txs if t.action == "stamp") == 510_000


@pytest.mark.asyncio
async def test_ensure_default_tiers_preserves_existing_and_adds_tier4(db_session: AsyncSession):
    # Имитируем существующую БД с кастомными уровнями 1–3
    db_session.add_all(
        [
            RewardTier(tier=1, min_spent_uzs=0, title="Кастом 1", drinks_description="Эспрессо"),
            RewardTier(tier=2, min_spent_uzs=150_000, title="Кастом 2", drinks_description="Латте"),
            RewardTier(tier=3, min_spent_uzs=250_000, title="Кастом 3", drinks_description="Раф"),
        ]
    )
    await db_session.commit()

    tiers = await ensure_default_tiers(db_session)
    assert [t.tier for t in tiers] == [1, 2, 3, 4]
    assert tiers[0].title == "Кастом 1"
    assert tiers[1].min_spent_uzs == 150_000
    assert tiers[3].title == "Премиум"
    assert tiers[3].min_spent_uzs == 500_000


@pytest.mark.asyncio
async def test_expired_qr_rejected(db_session: AsyncSession):
    client = User(telegram_id=303, role="client")
    db_session.add(client)
    await db_session.commit()
    await db_session.refresh(client)

    qr = QRToken(
        user_id=client.id,
        expires_at=datetime.now(timezone.utc) - timedelta(seconds=5),
        is_used=False,
    )
    db_session.add(qr)
    await db_session.commit()

    with pytest.raises(HTTPException) as exc_info:
        await scan_qr_token(db_session, qr.token)
    assert exc_info.value.status_code == 410


@pytest.mark.asyncio
async def test_qr_cleanup_keeps_single_active_token(db_session: AsyncSession):
    client = User(telegram_id=404, role="client")
    db_session.add(client)
    await db_session.commit()
    await db_session.refresh(client)

    qr1 = await issue_qr_token(db_session, client, ttl_seconds=90)
    qr2 = await issue_qr_token(db_session, client, ttl_seconds=90)
    qr3 = await issue_qr_token(db_session, client, ttl_seconds=90)

    tokens = (await db_session.execute(select(QRToken).where(QRToken.user_id == client.id))).scalars().all()
    assert len(tokens) == 1
    assert tokens[0].token == qr3.token
    assert qr1.token != qr2.token


@pytest.mark.asyncio
async def test_manual_shift_open_close(db_session: AsyncSession):
    assert await is_shift_open_db(db_session) is True
    await ensure_shift_open_db(db_session)

    state = await get_shift_state(db_session)
    state.is_open = False
    await db_session.commit()

    assert await is_shift_open_db(db_session) is False
    with pytest.raises(HTTPException) as exc_info:
        await ensure_shift_open_db(db_session)
    assert exc_info.value.status_code == 403

    state.is_open = True
    await db_session.commit()
    assert await is_shift_open_db(db_session) is True
    await ensure_shift_open_db(db_session)


@pytest.mark.asyncio
async def test_apply_multiple_stamps_rolls_over_coupons_and_keeps_single_amount(db_session: AsyncSession):
    tz = ZoneInfo("Asia/Tashkent")
    client = User(telegram_id=909, role="client", stamps_count=4, current_cycle_spent_uzs=100_000)
    barista = User(telegram_id=910, role="barista", barista_name="Тест")
    db_session.add_all([client, barista])
    await db_session.commit()
    await db_session.refresh(client)
    await db_session.refresh(barista)

    qr = await issue_qr_token(db_session, client, ttl_seconds=90)
    updated, earned_tier = await apply_stamp(
        db_session,
        qr.token,
        barista,
        amount_uzs=90_000,
        count=3,
        tz=tz,
    )
    # Было 4 + 3 = 7 -> 1 купон, остаётся 1 штамп; сумма чека 90 000 прибавлена ровно 1 раз
    assert updated.stamps_count == 1
    assert updated.free_coffees == 1
    assert updated.current_cycle_spent_uzs == 190_000
    assert earned_tier is not None and earned_tier.tier == 2

    txs = (
        await db_session.execute(
            select(Transaction).where(Transaction.client_id == client.id).order_by(Transaction.id.asc())
        )
    ).scalars().all()
    assert len(txs) == 3
    assert [t.amount_uzs for t in txs] == [90_000, 0, 0]
