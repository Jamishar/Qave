import uuid
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import QRToken, RewardCoupon, RewardTier, ShiftState, Transaction, User

STAMPS_TARGET = 6

DEFAULT_TIERS = (
    (1, 0, "Базовый", "Эспрессо / Американо"),
    (2, 180_000, "Классика", "Капучино / Латте / Флэт Уайт"),
    (3, 280_000, "Авторский", "Раф / Айс-латте / Авторские напитки"),
    (4, 500_000, "Премиум", "Любой напиток из меню + сезонный спешл"),
)


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def get_quarter_key(tz: ZoneInfo, now_utc: datetime | None = None) -> str:
    now_local = (_as_utc(now_utc) if now_utc else datetime.now(timezone.utc)).astimezone(tz)
    quarter = (now_local.month - 1) // 3 + 1
    return f"{now_local.year}-Q{quarter}"


def sync_quarter_spend(
    user: User,
    tz: ZoneInfo,
    now_utc: datetime | None = None,
) -> bool:
    """Reset user's accumulated spend when a new calendar quarter starts.

    Unused RewardCoupons are never affected.
    Returns True if the user record was modified.
    """
    current_q = get_quarter_key(tz, now_utc=now_utc)
    if user.spent_quarter_key is None:
        user.spent_quarter_key = current_q
        return True
    if user.spent_quarter_key != current_q:
        user.current_cycle_spent_uzs = 0
        user.spent_quarter_key = current_q
        return True
    return False


async def get_shift_state(db: AsyncSession) -> ShiftState:
    state = (await db.execute(select(ShiftState).where(ShiftState.id == 1))).scalar_one_or_none()
    if state is None:
        state = ShiftState(id=1, is_open=True)
        db.add(state)
        await db.commit()
        await db.refresh(state)
    return state


async def is_shift_open_db(db: AsyncSession) -> bool:
    return (await get_shift_state(db)).is_open


async def ensure_shift_open_db(db: AsyncSession) -> None:
    if not await is_shift_open_db(db):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Смена закрыта. Попросите менеджера открыть смену в разделе «Смена».",
        )


async def ensure_default_tiers(db: AsyncSession) -> list[RewardTier]:
    existing = (await db.execute(select(RewardTier).order_by(RewardTier.tier.asc()))).scalars().all()
    existing_ids = {t.tier for t in existing}
    missing = [
        RewardTier(tier=t, min_spent_uzs=m, title=title, drinks_description=desc)
        for t, m, title, desc in DEFAULT_TIERS
        if t not in existing_ids
    ]
    if missing:
        db.add_all(missing)
        await db.commit()
        existing = (await db.execute(select(RewardTier).order_by(RewardTier.tier.asc()))).scalars().all()
    return list(existing)


async def determine_reward_tier(db: AsyncSession, spent_uzs: int) -> RewardTier:
    tiers = await ensure_default_tiers(db)
    chosen = tiers[0]
    for tier in sorted(tiers, key=lambda t: (t.min_spent_uzs, t.tier)):
        if spent_uzs >= tier.min_spent_uzs:
            chosen = tier
    return chosen


async def get_active_coupons(db: AsyncSession, user_id: int) -> list[tuple[RewardCoupon, RewardTier]]:
    await ensure_default_tiers(db)
    rows = (
        await db.execute(
            select(RewardCoupon, RewardTier)
            .join(RewardTier, RewardCoupon.tier == RewardTier.tier)
            .where(RewardCoupon.user_id == user_id, RewardCoupon.is_used.is_(False))
            .order_by(RewardCoupon.created_at.asc(), RewardCoupon.id.asc())
        )
    ).all()
    return [(coupon, tier) for coupon, tier in rows]


async def issue_qr_token(db: AsyncSession, user: User, ttl_seconds: int) -> QRToken:
    now_utc = datetime.now(timezone.utc)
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


async def apply_stamp(
    db: AsyncSession,
    token: uuid.UUID,
    barista: User,
    amount_uzs: int,
    count: int = 1,
    tz: ZoneInfo | None = None,
    now_utc: datetime | None = None,
) -> tuple[User, RewardTier | None]:
    if amount_uzs < 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Сумма покупки не может быть отрицательной",
        )
    if count < 1 or count > 20:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Количество штампов должно быть от 1 до 20",
        )

    user_id = await _claim_qr_token_atomically(db, token)

    client_res = await db.execute(select(User).where(User.id == user_id).with_for_update())
    client = client_res.scalar_one_or_none()
    if client is None:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Клиент не найден")

    active_tz = tz or ZoneInfo("Asia/Tashkent")
    sync_quarter_spend(client, active_tz, now_utc=now_utc)

    client.current_cycle_spent_uzs += amount_uzs
    earned_tier: RewardTier | None = None

    for idx in range(count):
        if client.stamps_count < STAMPS_TARGET - 1:
            client.stamps_count += 1
        else:
            earned_tier = await determine_reward_tier(db, client.current_cycle_spent_uzs)
            db.add(RewardCoupon(user_id=client.id, tier=earned_tier.tier, is_used=False))
            client.stamps_count = 0
            # Сумма трат и достигнутый уровень НЕ сбрасываются при получении купона —
            # сброс происходит только при смене календарного квартала.
            client.free_coffees += 1

        db.add(
            Transaction(
                client_id=client.id,
                barista_id=barista.id,
                action="stamp",
                amount_uzs=amount_uzs if idx == 0 else 0,
            )
        )

    await db.commit()
    await db.refresh(client)
    return client, earned_tier


async def redeem_coupon(
    db: AsyncSession,
    token: uuid.UUID,
    barista: User,
    coupon_id: int,
) -> tuple[User, RewardTier, int]:
    user_id = await _claim_qr_token_atomically(db, token)

    client_res = await db.execute(select(User).where(User.id == user_id).with_for_update())
    client = client_res.scalar_one_or_none()
    if client is None:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Клиент не найден")

    coupon_res = await db.execute(
        select(RewardCoupon)
        .where(
            RewardCoupon.id == coupon_id,
            RewardCoupon.user_id == client.id,
            RewardCoupon.is_used.is_(False),
        )
        .with_for_update()
    )
    coupon = coupon_res.scalar_one_or_none()
    if coupon is None:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Выбранный купон не найден или уже использован",
        )

    tier_res = await db.execute(select(RewardTier).where(RewardTier.tier == coupon.tier))
    tier_info = tier_res.scalar_one()

    coupon.is_used = True
    remaining = (
        await db.execute(
            select(func.count(RewardCoupon.id)).where(
                RewardCoupon.user_id == client.id,
                RewardCoupon.is_used.is_(False),
                RewardCoupon.id != coupon.id,
            )
        )
    ).scalar_one()
    client.free_coffees = int(remaining)

    db.add(
        Transaction(
            client_id=client.id,
            barista_id=barista.id,
            action="redeem",
            amount_uzs=0,
        )
    )
    await db.commit()
    await db.refresh(client)
    return client, tier_info, int(remaining)
