from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.database import Base
from app.models import QRToken, Transaction, User
from app.services.loyalty import apply_stamp, issue_qr_token, redeem_free_coffee, scan_qr_token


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
async def test_stamp_cycle_and_redeem(db_session: AsyncSession):
    client = User(telegram_id=101, role="client")
    barista = User(telegram_id=202, role="barista", barista_name="Аня")
    db_session.add_all([client, barista])
    await db_session.commit()
    await db_session.refresh(client)
    await db_session.refresh(barista)

    # Первые 4 штампа: 1, 2, 3, 4
    for expected in range(1, 5):
        qr = await issue_qr_token(db_session, client, ttl_seconds=90)
        scanned = await scan_qr_token(db_session, qr.token)
        assert scanned.id == client.id

        updated, earned = await apply_stamp(db_session, qr.token, barista)
        assert updated.stamps_count == expected
        assert updated.free_coffees == 0
        assert earned is False

    # 5-й штамп: сброс в 0 и +1 бесплатный кофе
    qr5 = await issue_qr_token(db_session, client, ttl_seconds=90)
    updated, earned = await apply_stamp(db_session, qr5.token, barista)
    assert updated.stamps_count == 0
    assert updated.free_coffees == 1
    assert earned is True

    # Повторное использование того же QR должно падать с 409
    with pytest.raises(HTTPException) as exc_info:
        await apply_stamp(db_session, qr5.token, barista)
    assert exc_info.value.status_code == 409

    # Списание бесплатного кофе
    qr_redeem = await issue_qr_token(db_session, client, ttl_seconds=90)
    redeemed = await redeem_free_coffee(db_session, qr_redeem.token, barista)
    assert redeemed.free_coffees == 0
    assert redeemed.stamps_count == 0

    # Повторное списание при 0 бесплатных кофе -> 400
    qr_empty = await issue_qr_token(db_session, client, ttl_seconds=90)
    with pytest.raises(HTTPException) as exc_info:
        await redeem_free_coffee(db_session, qr_empty.token, barista)
    assert exc_info.value.status_code == 400

    txs = (await db_session.execute(select(Transaction))).scalars().all()
    assert len(txs) == 6
    assert sum(1 for t in txs if t.action == "stamp") == 5
    assert sum(1 for t in txs if t.action == "redeem") == 1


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

