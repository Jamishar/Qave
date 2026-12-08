from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.database import Base
from app.models import QRToken, RewardCoupon, Transaction, User
from app.services.loyalty import (
    apply_stamp,
    get_active_coupons,
    is_shift_open,
    issue_qr_token,
    redeem_coupon,
    scan_qr_token,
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
async def test_stamp_cycle_7_tiers_and_redeem(db_session: AsyncSession):
    client = User(telegram_id=101, role="client")
    barista = User(telegram_id=202, role="barista", barista_name="Аня")
    db_session.add_all([client, barista])
    await db_session.commit()
    await db_session.refresh(client)
    await db_session.refresh(barista)

    # Первые 6 штампов по 30 000 сум = 180 000 сум
    for expected in range(1, 7):
        qr = await issue_qr_token(db_session, client, ttl_seconds=90)
        scanned = await scan_qr_token(db_session, qr.token)
        assert scanned.id == client.id

        updated, earned_tier = await apply_stamp(db_session, qr.token, barista, amount_uzs=30_000)
        assert updated.stamps_count == expected
        assert updated.current_cycle_spent_uzs == expected * 30_000
        assert earned_tier is None

    # 7-й штамп на 30 000 сум -> итого 210 000 сум -> Уровень 2 (Классика, >= 180 000)
    qr7 = await issue_qr_token(db_session, client, ttl_seconds=90)
    updated, earned_tier = await apply_stamp(db_session, qr7.token, barista, amount_uzs=30_000)
    assert updated.stamps_count == 0
    assert updated.current_cycle_spent_uzs == 0
    assert earned_tier is not None
    assert earned_tier.tier == 2

    coupons = await get_active_coupons(db_session, client.id)
    assert len(coupons) == 1
    coupon_id = coupons[0][0].id

    # Повторное использование того же QR -> 409
    with pytest.raises(HTTPException) as exc_info:
        await apply_stamp(db_session, qr7.token, barista, amount_uzs=30_000)
    assert exc_info.value.status_code == 409

    # Списание купона
    qr_redeem = await issue_qr_token(db_session, client, ttl_seconds=90)
    redeemed, tier_info, remaining = await redeem_coupon(db_session, qr_redeem.token, barista, coupon_id)
    assert tier_info.tier == 2
    assert remaining == 0
    assert redeemed.free_coffees == 0

    # Повторное списание того же купона -> 400
    qr_again = await issue_qr_token(db_session, client, ttl_seconds=90)
    with pytest.raises(HTTPException) as exc_info:
        await redeem_coupon(db_session, qr_again.token, barista, coupon_id)
    assert exc_info.value.status_code == 400

    txs = (await db_session.execute(select(Transaction))).scalars().all()
    assert len(txs) == 8
    assert sum(t.amount_uzs for t in txs if t.action == "stamp") == 210_000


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


def test_shift_hours_tashkent():
    tz = ZoneInfo("Asia/Tashkent")
    # 07:59 Ташкент = 02:59 UTC -> закрыто
    assert is_shift_open(tz, now_utc=datetime(2026, 12, 8, 2, 59, tzinfo=timezone.utc)) is False
    # 08:00 Ташкент = 03:00 UTC -> открыто
    assert is_shift_open(tz, now_utc=datetime(2026, 12, 8, 3, 0, tzinfo=timezone.utc)) is True
    # 22:59 Ташкент = 17:59 UTC -> открыто
    assert is_shift_open(tz, now_utc=datetime(2026, 12, 8, 17, 59, tzinfo=timezone.utc)) is True
    # 23:00 Ташкент = 18:00 UTC -> закрыто
    assert is_shift_open(tz, now_utc=datetime(2026, 12, 8, 18, 0, tzinfo=timezone.utc)) is False
