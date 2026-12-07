import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import delete, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import QRToken, Transaction, User

STAMPS_TARGET = 5


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


async def issue_qr_token(db: AsyncSession, user: User, ttl_seconds: int) -> QRToken:
    now_utc = datetime.now(timezone.utc)
    # Удаляем старые неиспользованные или протухшие токены этого клиента,
    # чтобы таблица qr_tokens не разрасталась от автообновления каждые 60 сек.
    await db.execute(
        delete(QRToken)
        .where(
            QRToken.user_id == user.id,
            or_(QRToken.is_used.is_(False), QRToken.expires_at < now_utc),
        )
        .execution_options(synchronize_session=False)
    )

    expires_at = now_utc + timedelta(seconds=ttl_seconds)
    qr = QRToken(
        token=uuid.uuid4(),
        user_id=user.id,
        expires_at=expires_at,
        is_used=False,
    )
    db.add(qr)
    await db.commit()
    await db.refresh(qr)
    return qr


def _validate_qr_state(qr: QRToken | None) -> QRToken:
    if qr is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="QR-код не найден",
        )
    if qr.is_used:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Этот QR-код уже использован. Попросите клиента обновить код.",
        )
    if _as_utc(qr.expires_at) <= datetime.now(timezone.utc):
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="Срок действия QR-кода истёк. Попросите клиента обновить код.",
        )
    return qr


async def _claim_qr_token_atomically(db: AsyncSession, token: uuid.UUID) -> int:
    """Atomically mark QR token as used and return owner's user_id."""
    now_utc = datetime.now(timezone.utc)
    claim_res = await db.execute(
        update(QRToken)
        .where(
            QRToken.token == token,
            QRToken.is_used.is_(False),
            QRToken.expires_at > now_utc,
        )
        .values(is_used=True)
        .returning(QRToken.user_id)
        .execution_options(synchronize_session=False)
    )
    user_id = claim_res.scalar_one_or_none()
    if user_id is not None:
        return user_id

    # Определяем точную причину отказа (404 / 409 / 410)
    res = await db.execute(select(QRToken).where(QRToken.token == token))
    _validate_qr_state(res.scalar_one_or_none())
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail="Этот QR-код уже использован. Попросите клиента обновить код.",
    )


async def scan_qr_token(db: AsyncSession, token: uuid.UUID) -> User:
    res = await db.execute(select(QRToken).where(QRToken.token == token))
    qr = _validate_qr_state(res.scalar_one_or_none())

    client_res = await db.execute(select(User).where(User.id == qr.user_id))
    client = client_res.scalar_one_or_none()
    if client is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Клиент не найден")
    return client


async def apply_stamp(db: AsyncSession, token: uuid.UUID, barista: User) -> tuple[User, bool]:
    user_id = await _claim_qr_token_atomically(db, token)

    client_res = await db.execute(select(User).where(User.id == user_id).with_for_update())
    client = client_res.scalar_one_or_none()
    if client is None:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Клиент не найден")

    earned_free_coffee = False
    if client.stamps_count < STAMPS_TARGET - 1:
        client.stamps_count += 1
    else:
        client.stamps_count = 0
        client.free_coffees += 1
        earned_free_coffee = True

    db.add(
        Transaction(
            client_id=client.id,
            barista_id=barista.id,
            action="stamp",
        )
    )
    await db.commit()
    await db.refresh(client)
    return client, earned_free_coffee


async def redeem_free_coffee(db: AsyncSession, token: uuid.UUID, barista: User) -> User:
    user_id = await _claim_qr_token_atomically(db, token)

    client_res = await db.execute(select(User).where(User.id == user_id).with_for_update())
    client = client_res.scalar_one_or_none()
    if client is None:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Клиент не найден")

    if client.free_coffees < 1:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="У клиента нет доступных бесплатных кофе",
        )

    client.free_coffees -= 1
    db.add(
        Transaction(
            client_id=client.id,
            barista_id=barista.id,
            action="redeem",
        )
    )
    await db.commit()
    await db.refresh(client)
    return client
