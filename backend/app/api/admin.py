import asyncio
import io
import secrets
from datetime import date, datetime, timedelta, timezone

from aiogram.types import BufferedInputFile
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy import case, distinct, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.bot.bot import get_bot
from app.config import Settings, get_settings
from app.database import async_session_maker, get_db
from app.models import AutoBroadcastSlot, Broadcast, InviteToken, RewardCoupon, RewardTier, ShiftState, Transaction, User
from app.schemas import (
    AdjustStampsRequest,
    AdjustStampsResponse,
    AdminReportResponse,
    AdminStatsResponse,
    AdminUserItem,
    AdminUsersPageResponse,
    AutoBroadcastSlotItem,
    BaristaItem,
    BroadcastAcceptedResponse,
    BroadcastEditRequest,
    BroadcastItem,
    BroadcastsPageResponse,
    CouponItem,
    DailyReportRow,
    InviteCreateRequest,
    InviteCreateResponse,
    RenameStaffRequest,
    RewardTierItem,
    RewardTierUpdateRequest,
    ShiftClientDetailResponse,
    ShiftStatusUpdateRequest,
    ShiftSummaryResponse,
    ShiftTransactionItem,
    UsersExportResponse,
)
from app.security import require_roles
from app.services.broadcast import (
    DEFAULT_SLOTS,
    delete_broadcast_messages,
    edit_broadcast_messages,
    ensure_default_slots,
    run_broadcast,
)
from app.services.loyalty import (
    STAMPS_TARGET,
    determine_reward_tier,
    ensure_default_tiers,
    get_active_coupons,
    get_quarter_key,
    get_shift_state,
    sync_quarter_spend,
)
from app.services.reports import PeriodType, build_period_report, build_report_xlsx

router = APIRouter(prefix="/api/admin", tags=["admin"])
admin_only = require_roles("director", "admin")
staff_manager = require_roles("manager", "director", "admin")

MAX_IMAGE_BYTES = 8 * 1024 * 1024  # 8 MB
_cached_bot_username: str | None = None
_background_tasks: set[asyncio.Task] = set()


async def _get_bot_username() -> str:
    global _cached_bot_username
    if _cached_bot_username:
        return _cached_bot_username
    bot = get_bot()
    if bot is None:
        return "your_bot"
    me = await bot.get_me()
    _cached_bot_username = me.username or "your_bot"
    return _cached_bot_username


def _display_name(u: User) -> str:
    parts = [p for p in (u.first_name, u.last_name) if p]
    if parts:
        return " ".join(parts)
    if u.barista_name:
        return u.barista_name
    if u.username:
        return f"@{u.username}"
    return f"Клиент #{u.id}"


@router.get("/stats", response_model=AdminStatsResponse)
async def get_stats(
    _admin: User = Depends(admin_only),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AdminStatsResponse:
    now_local = datetime.now(settings.tz)
    start_of_today_utc = now_local.replace(
        hour=0, minute=0, second=0, microsecond=0
    ).astimezone(timezone.utc)

    today_clients = (
        await db.execute(
            select(func.count(distinct(Transaction.client_id))).where(
                Transaction.created_at >= start_of_today_utc
            )
        )
    ).scalar_one()

    today_raw_stamps = (
        await db.execute(
            select(func.count(Transaction.id)).where(
                Transaction.action == "stamp",
                Transaction.created_at >= start_of_today_utc,
            )
        )
    ).scalar_one()

    today_adjust_plus = (
        await db.execute(
            select(func.count(Transaction.id)).where(
                Transaction.action == "adjust_plus",
                Transaction.created_at >= start_of_today_utc,
            )
        )
    ).scalar_one()

    today_adjust_minus = (
        await db.execute(
            select(func.count(Transaction.id)).where(
                Transaction.action == "adjust_minus",
                Transaction.created_at >= start_of_today_utc,
            )
        )
    ).scalar_one()

    today_stamps = max(0, today_raw_stamps + today_adjust_plus - today_adjust_minus)

    today_redeems = (
        await db.execute(
            select(func.count(Transaction.id)).where(
                Transaction.action == "redeem",
                Transaction.created_at >= start_of_today_utc,
            )
        )
    ).scalar_one()

    return AdminStatsResponse(
        today_clients=today_clients,
        today_stamps=today_stamps,
        today_redeems=today_redeems,
        today_adjust_plus=today_adjust_plus,
        today_adjust_minus=today_adjust_minus,
    )


@router.get("/report", response_model=AdminReportResponse)
async def get_report(
    period: PeriodType = Query(default="month"),
    target_date: date | None = Query(default=None, alias="date"),
    year: int | None = Query(default=None, ge=2020, le=2100),
    month: int | None = Query(default=None, ge=1, le=12),
    quarter: int | None = Query(default=None, ge=1, le=4),
    _admin: User = Depends(admin_only),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AdminReportResponse:
    report = await build_period_report(
        db,
        period=period,
        target_date=target_date,
        tz=settings.tz,
        year=year,
        month=month,
        quarter=quarter,
    )
    return AdminReportResponse(
        period=report.period,
        label=report.label,
        unique_clients=report.unique_clients,
        new_users=report.new_users,
        stamps=report.stamps,
        redeems=report.redeems,
        adjust_plus=report.adjust_plus,
        adjust_minus=report.adjust_minus,
        daily=[
            DailyReportRow(
                date=row.date,
                unique_clients=row.unique_clients,
                stamps=row.stamps,
                redeems=row.redeems,
                adjust_plus=row.adjust_plus,
                adjust_minus=row.adjust_minus,
            )
            for row in report.daily
        ],
    )


@router.post("/report/export", response_model=UsersExportResponse)
async def export_report_csv(
    period: PeriodType = Query(default="month"),
    target_date: date | None = Query(default=None, alias="date"),
    year: int | None = Query(default=None, ge=2020, le=2100),
    month: int | None = Query(default=None, ge=1, le=12),
    quarter: int | None = Query(default=None, ge=1, le=4),
    admin: User = Depends(admin_only),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> UsersExportResponse:
    bot = get_bot()
    if bot is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Бот не настроен — невозможно отправить файл",
        )

    report = await build_period_report(
        db,
        period=period,
        target_date=target_date,
        tz=settings.tz,
        year=year,
        month=month,
        quarter=quarter,
    )
    xlsx_bytes = build_report_xlsx(report)
    stamp = datetime.now(settings.tz).strftime("%Y-%m-%d_%H-%M")
    filename = f"qave_report_{period}_{stamp}.xlsx"

    try:
        await bot.send_document(
            chat_id=admin.telegram_id,
            document=BufferedInputFile(xlsx_bytes, filename=filename),
            caption=(
                f"Отчёт Qave — {report.label}\n"
                f"Гостей: {report.unique_clients} | Штампов: {report.stamps} | Бесплатных кофе: {report.redeems}"
            ),
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Не удалось отправить файл в чат с ботом. Проверьте, что бот не заблокирован.",
        ) from exc

    return UsersExportResponse()


@router.get("/users", response_model=AdminUsersPageResponse)
async def list_users(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    search: str = Query(default=""),
    filter_by: str = Query(default="all", alias="filter"),
    _admin: User = Depends(admin_only),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AdminUsersPageResponse:
    tx_agg = (
        select(
            Transaction.client_id.label("client_id"),
            func.sum(case((Transaction.action == "stamp", 1), else_=0)).label("total_stamps"),
            func.max(Transaction.created_at).label("last_visit_at"),
        )
        .group_by(Transaction.client_id)
        .subquery()
    )

    conditions = []
    q = search.strip()
    if q:
        pattern = f"%{q}%"
        search_conds = [
            User.first_name.ilike(pattern),
            User.last_name.ilike(pattern),
            User.username.ilike(pattern),
            User.barista_name.ilike(pattern),
        ]
        if q.isdigit():
            search_conds.append(User.telegram_id == int(q))
        conditions.append(or_(*search_conds))

    if filter_by == "free":
        conditions.append(User.free_coffees > 0)
    elif filter_by == "blocked":
        conditions.append(User.is_blocked.is_(True))
    elif filter_by == "inactive":
        cutoff = datetime.now(timezone.utc) - timedelta(days=14)
        conditions.append(tx_agg.c.last_visit_at <= cutoff)

    base_from = select(
        User,
        func.coalesce(tx_agg.c.total_stamps, 0).label("total_stamps"),
        tx_agg.c.last_visit_at.label("last_visit_at"),
    ).outerjoin(tx_agg, User.id == tx_agg.c.client_id)

    count_stmt = select(func.count(User.id)).select_from(User).outerjoin(
        tx_agg, User.id == tx_agg.c.client_id
    )
    if conditions:
        base_from = base_from.where(*conditions)
        count_stmt = count_stmt.where(*conditions)

    total = (await db.execute(count_stmt)).scalar_one()
    rows = (
        await db.execute(
            base_from.order_by(
                tx_agg.c.last_visit_at.desc().nullslast(),
                User.id.desc(),
            )
            .limit(limit)
            .offset(offset)
        )
    ).all()

    current_q = get_quarter_key(settings.tz)
    return AdminUsersPageResponse(
        total=total,
        limit=limit,
        offset=offset,
        items=[
            AdminUserItem(
                id=u.id,
                telegram_id=u.telegram_id,
                first_name=u.first_name,
                last_name=u.last_name,
                username=u.username,
                role=u.role,
                barista_name=u.barista_name,
                stamps_count=u.stamps_count,
                current_cycle_spent_uzs=(
                    0
                    if (u.spent_quarter_key is not None and u.spent_quarter_key != current_q)
                    else u.current_cycle_spent_uzs
                ),
                free_coffees=u.free_coffees,
                total_stamps=int(total_stamps or 0),
                last_visit_at=last_visit_at,
                created_at=u.created_at,
                is_blocked=u.is_blocked,
            )
            for u, total_stamps, last_visit_at in rows
        ],
    )


@router.post("/users/export", response_model=UsersExportResponse)
async def export_users_csv(
    admin: User = Depends(admin_only),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> UsersExportResponse:
    bot = get_bot()
    if bot is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Бот не настроен — невозможно отправить файл",
        )

    tx_agg = (
        select(
            Transaction.client_id.label("client_id"),
            func.sum(case((Transaction.action == "stamp", 1), else_=0)).label("total_stamps"),
            func.max(Transaction.created_at).label("last_visit_at"),
        )
        .group_by(Transaction.client_id)
        .subquery()
    )

    rows = (
        await db.execute(
            select(
                User,
                func.coalesce(tx_agg.c.total_stamps, 0).label("total_stamps"),
                tx_agg.c.last_visit_at.label("last_visit_at"),
            )
            .outerjoin(tx_agg, User.id == tx_agg.c.client_id)
            .order_by(User.id.asc())
        )
    ).all()

    wb = Workbook()
    ws = wb.active
    ws.title = "Клиенты"

    headers = [
        "Имя",
        "Username",
        "Роль",
        "Штампы",
        "Бесплатных кофе",
        "Всего покупок",
        "Последний визит",
        "Дата регистрации",
        "Статус",
        "Telegram ID",
    ]
    ws.append(headers)

    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="5F6B36", end_color="5F6B36", fill_type="solid")
    for cell in ws[1]:
        cell.font = header_font
        cell.fill = header_fill

    role_labels = {
        "admin": "Админ",
        "director": "Директор",
        "manager": "Менеджер",
        "barista": "Бармен",
        "client": "Клиент",
    }
    for u, total_stamps, last_visit_at in rows:
        last_visit_str = (
            last_visit_at.astimezone(settings.tz).strftime("%Y-%m-%d %H:%M")
            if last_visit_at
            else ""
        )
        created_str = (
            u.created_at.astimezone(settings.tz).strftime("%Y-%m-%d %H:%M")
            if u.created_at
            else ""
        )
        ws.append(
            [
                _display_name(u),
                f"@{u.username}" if u.username else "",
                role_labels.get(u.role, u.role),
                u.stamps_count,
                u.free_coffees,
                int(total_stamps or 0),
                last_visit_str,
                created_str,
                "Заблокировал бота" if u.is_blocked else "Активен",
                u.telegram_id,
            ]
        )
        for col_idx in (4, 5, 6):
            ws.cell(row=ws.max_row, column=col_idx).alignment = Alignment(horizontal="right")

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    for col in ws.columns:
        max_len = max(len("" if c.value is None else str(c.value)) for c in col)
        ws.column_dimensions[get_column_letter(col[0].column)].width = min(max(max_len + 4, 12), 36)

    out = io.BytesIO()
    wb.save(out)
    xlsx_bytes = out.getvalue()
    date_str = datetime.now(settings.tz).strftime("%Y-%m-%d_%H-%M")
    filename = f"qave_clients_{date_str}.xlsx"

    try:
        await bot.send_document(
            chat_id=admin.telegram_id,
            document=BufferedInputFile(xlsx_bytes, filename=filename),
            caption=f"Выгрузка базы клиентов ({len(rows)} записей)",
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Не удалось отправить файл в чат с ботом. Проверьте, что бот не заблокирован.",
        ) from exc

    return UsersExportResponse()


@router.get("/baristas", response_model=list[BaristaItem])
async def list_baristas(
    actor: User = Depends(staff_manager),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[BaristaItem]:
    if actor.role == "admin":
        visible_roles = ["barista", "manager", "director", "admin"]
    elif actor.role == "director":
        visible_roles = ["barista", "manager"]
    else:
        visible_roles = ["barista"]
    res = await db.execute(
        select(User)
        .where(User.role.in_(visible_roles))
        .order_by(
            case(
                (User.role == "admin", 0),
                (User.role == "director", 1),
                (User.role == "manager", 2),
                else_=3,
            ),
            User.id.asc(),
        )
    )
    staff = res.scalars().all()
    return [
        BaristaItem(
            id=u.id,
            telegram_id=u.telegram_id,
            role=u.role,  # type: ignore[arg-type]
            barista_name=u.barista_name or _display_name(u),
            is_protected=(u.telegram_id in settings.admin_ids or u.id == actor.id),
        )
        for u in staff
    ]


@router.post("/invite", response_model=InviteCreateResponse)
async def create_invite(
    payload: InviteCreateRequest,
    actor: User = Depends(staff_manager),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> InviteCreateResponse:
    if actor.role == "manager" and payload.role != "barista":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Менеджер может приглашать только барменов",
        )
    if actor.role == "director" and payload.role not in ("barista", "manager"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Директор может приглашать только менеджеров и барменов",
        )

    barista_name = payload.barista_name.strip()
    if not barista_name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Укажите имя сотрудника",
        )

    token = secrets.token_urlsafe(24)
    expires_at = datetime.now(timezone.utc) + timedelta(hours=settings.invite_ttl_hours)

    invite = InviteToken(
        token=token,
        role=payload.role,
        barista_name=barista_name,
        is_used=False,
        expires_at=expires_at,
    )
    db.add(invite)
    await db.commit()

    bot_username = await _get_bot_username()
    prefix = {
        "admin": "admin",
        "director": "director",
        "manager": "manager",
        "barista": "barista",
    }[payload.role]
    invite_url = f"https://t.me/{bot_username}?start={prefix}_{token}"

    return InviteCreateResponse(
        token=token,
        role=payload.role,
        barista_name=barista_name,
        invite_url=invite_url,
        expires_at=expires_at,
    )


@router.patch("/baristas/{user_id}", response_model=BaristaItem)
async def rename_barista(
    user_id: int,
    payload: RenameStaffRequest,
    actor: User = Depends(staff_manager),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> BaristaItem:
    new_name = payload.barista_name.strip()
    if not new_name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Укажите имя сотрудника",
        )
    res = await db.execute(select(User).where(User.id == user_id))
    user = res.scalar_one_or_none()
    if user is None or user.role not in ("barista", "manager", "director", "admin"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Сотрудник не найден")
    if actor.role == "manager" and user.role != "barista":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Менеджер может переименовывать только барменов",
        )
    if actor.role == "director" and user.role not in ("barista", "manager"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Директор может переименовывать только менеджеров и барменов",
        )
    user.barista_name = new_name
    await db.commit()
    await db.refresh(user)
    return BaristaItem(
        id=user.id,
        telegram_id=user.telegram_id,
        role=user.role,  # type: ignore[arg-type]
        barista_name=user.barista_name or _display_name(user),
        is_protected=(user.telegram_id in settings.admin_ids or user.id == actor.id),
    )


@router.delete("/baristas/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def demote_barista(
    user_id: int,
    actor: User = Depends(staff_manager),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> None:
    res = await db.execute(select(User).where(User.id == user_id))
    user = res.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Пользователь не найден")
    if actor.role == "manager" and user.role != "barista":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Менеджер может разжаловать только бармена",
        )
    if actor.role == "director" and user.role not in ("barista", "manager"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Директор может разжаловать только менеджеров и барменов",
        )
    if user.id == actor.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Нельзя разжаловать самого себя",
        )
    if user.telegram_id in settings.admin_ids:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Нельзя разжаловать главного администратора",
        )
    user.role = "client"
    user.barista_name = None
    await db.commit()


@router.get("/shift/client/{client_id}", response_model=ShiftClientDetailResponse)
async def get_shift_client_detail(
    client_id: int,
    _actor: User = Depends(staff_manager),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ShiftClientDetailResponse:
    user = (await db.execute(select(User).where(User.id == client_id))).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Клиент не найден")

    if sync_quarter_spend(user, settings.tz):
        await db.commit()
        await db.refresh(user)

    active_coupons = await get_active_coupons(db, user.id)
    tx_stats = (
        await db.execute(
            select(
                func.count(Transaction.id).filter(Transaction.action == "stamp"),
                func.max(Transaction.created_at),
            ).where(Transaction.client_id == user.id)
        )
    ).one()

    return ShiftClientDetailResponse(
        id=user.id,
        telegram_id=user.telegram_id,
        first_name=user.first_name,
        last_name=user.last_name,
        username=user.username,
        role=user.role,
        barista_name=user.barista_name,
        stamps_count=user.stamps_count,
        stamps_target=STAMPS_TARGET,
        current_cycle_spent_uzs=user.current_cycle_spent_uzs,
        free_coffees=len(active_coupons),
        coupons=[
            CouponItem(
                id=c.id,
                tier=t.tier,
                title=t.title,
                drinks_description=t.drinks_description,
                created_at=c.created_at,
            )
            for c, t in active_coupons
        ],
        total_stamps=int(tx_stats[0] or 0),
        last_visit_at=tx_stats[1],
        created_at=user.created_at,
        is_blocked=user.is_blocked,
    )


@router.get("/shift", response_model=ShiftSummaryResponse)
async def get_shift_summary(
    _actor: User = Depends(staff_manager),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ShiftSummaryResponse:
    now_local = datetime.now(settings.tz)
    start_of_today_utc = now_local.replace(
        hour=0, minute=0, second=0, microsecond=0
    ).astimezone(timezone.utc)

    today_raw_stamps = (
        await db.execute(
            select(func.count(Transaction.id)).where(
                Transaction.action == "stamp",
                Transaction.created_at >= start_of_today_utc,
            )
        )
    ).scalar_one()

    today_adjust_plus = (
        await db.execute(
            select(func.count(Transaction.id)).where(
                Transaction.action == "adjust_plus",
                Transaction.created_at >= start_of_today_utc,
            )
        )
    ).scalar_one()

    today_adjust_minus = (
        await db.execute(
            select(func.count(Transaction.id)).where(
                Transaction.action == "adjust_minus",
                Transaction.created_at >= start_of_today_utc,
            )
        )
    ).scalar_one()

    today_stamps = max(0, today_raw_stamps + today_adjust_plus - today_adjust_minus)

    today_redeems = (
        await db.execute(
            select(func.count(Transaction.id)).where(
                Transaction.action == "redeem",
                Transaction.created_at >= start_of_today_utc,
            )
        )
    ).scalar_one()

    client_user = aliased(User)
    barista_user = aliased(User)

    rows = (
        await db.execute(
            select(Transaction, client_user, barista_user)
            .join(client_user, Transaction.client_id == client_user.id)
            .join(barista_user, Transaction.barista_id == barista_user.id)
            .where(Transaction.created_at >= start_of_today_utc)
            .order_by(Transaction.created_at.desc(), Transaction.id.desc())
            .limit(30)
        )
    ).all()

    items: list[ShiftTransactionItem] = []
    for tx, client_u, barista_u in rows:
        items.append(
            ShiftTransactionItem(
                id=tx.id,
                action=tx.action,  # type: ignore[arg-type]
                client_id=client_u.id,
                client_label=_display_name(client_u),
                barista_id=barista_u.id,
                barista_name=barista_u.barista_name or _display_name(barista_u),
                amount_uzs=tx.amount_uzs,
                created_at=tx.created_at,
            )
        )

    shift_state = await get_shift_state(db)
    shift_actor_name: str | None = None
    if shift_state.updated_by is not None:
        shift_actor = (
            await db.execute(select(User).where(User.id == shift_state.updated_by))
        ).scalar_one_or_none()
        if shift_actor is not None:
            shift_actor_name = shift_actor.barista_name or _display_name(shift_actor)

    return ShiftSummaryResponse(
        is_shift_open=shift_state.is_open,
        shift_updated_by_name=shift_actor_name,
        shift_updated_at=shift_state.updated_at,
        today_stamps=today_stamps,
        today_redeems=today_redeems,
        today_adjust_plus=today_adjust_plus,
        today_adjust_minus=today_adjust_minus,
        transactions=items,
    )


@router.put("/shift/status", response_model=ShiftSummaryResponse)
async def set_shift_status(
    payload: ShiftStatusUpdateRequest,
    actor: User = Depends(staff_manager),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ShiftSummaryResponse:
    shift_state = await get_shift_state(db)
    shift_state.is_open = payload.is_open
    shift_state.updated_by = actor.id
    shift_state.updated_at = datetime.now(timezone.utc)
    await db.commit()
    return await get_shift_summary(_actor=actor, db=db, settings=settings)


@router.post("/shift/adjust", response_model=AdjustStampsResponse)
async def adjust_client_stamps(
    payload: AdjustStampsRequest,
    actor: User = Depends(staff_manager),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AdjustStampsResponse:
    raw = payload.query.strip()
    if not raw:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Укажите @username или Telegram ID клиента",
        )

    client: User | None = None
    if raw.isdigit():
        num = int(raw)
        res = await db.execute(select(User).where(User.telegram_id == num).with_for_update())
        client = res.scalar_one_or_none()
        if client is None:
            res = await db.execute(select(User).where(User.id == num).with_for_update())
            client = res.scalar_one_or_none()
    else:
        uname = raw.lstrip("@").lower()
        res = await db.execute(
            select(User).where(func.lower(User.username) == uname).with_for_update()
        )
        client = res.scalar_one_or_none()

    if client is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Клиент не найден")

    sync_quarter_spend(client, settings.tz)

    if payload.delta == 1:
        client.current_cycle_spent_uzs += payload.amount_uzs
        for idx in range(payload.count):
            if client.stamps_count < STAMPS_TARGET - 1:
                client.stamps_count += 1
            else:
                tier = await determine_reward_tier(db, client.current_cycle_spent_uzs)
                db.add(RewardCoupon(user_id=client.id, tier=tier.tier, is_used=False))
                client.stamps_count = 0
                client.free_coffees += 1
            db.add(
                Transaction(
                    client_id=client.id,
                    barista_id=actor.id,
                    action="adjust_plus",
                    amount_uzs=payload.amount_uzs if idx == 0 else 0,
                )
            )
    else:
        client.current_cycle_spent_uzs = max(0, client.current_cycle_spent_uzs - payload.amount_uzs)
        for idx in range(payload.count):
            if client.stamps_count > 0:
                client.stamps_count -= 1
            else:
                last_coupon = (
                    await db.execute(
                        select(RewardCoupon)
                        .where(RewardCoupon.user_id == client.id, RewardCoupon.is_used.is_(False))
                        .order_by(RewardCoupon.id.desc())
                        .limit(1)
                    )
                ).scalar_one_or_none()
                if last_coupon is not None:
                    last_coupon.is_used = True
                    client.free_coffees = max(0, client.free_coffees - 1)
                    client.stamps_count = STAMPS_TARGET - 1
                elif client.free_coffees > 0:
                    client.free_coffees -= 1
                    client.stamps_count = STAMPS_TARGET - 1
                else:
                    await db.rollback()
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="У клиента недостаточно штампов и активных купонов для списания",
                    )
            db.add(
                Transaction(
                    client_id=client.id,
                    barista_id=actor.id,
                    action="adjust_minus",
                    amount_uzs=payload.amount_uzs if idx == 0 else 0,
                )
            )

    await db.commit()
    await db.refresh(client)

    return AdjustStampsResponse(
        client_id=client.id,
        client_label=_display_name(client),
        stamps_count=client.stamps_count,
        free_coffees=client.free_coffees,
        stamps_delta=payload.delta * payload.count,
    )


@router.get("/tiers", response_model=list[RewardTierItem])
async def get_tiers(
    _admin: User = Depends(admin_only),
    db: AsyncSession = Depends(get_db),
) -> list[RewardTierItem]:
    tiers = await ensure_default_tiers(db)
    return [
        RewardTierItem(
            tier=t.tier,
            min_spent_uzs=t.min_spent_uzs,
            title=t.title,
            drinks_description=t.drinks_description,
        )
        for t in tiers
    ]


@router.put("/tiers/{tier_id}", response_model=RewardTierItem)
async def update_tier(
    tier_id: int,
    payload: RewardTierUpdateRequest,
    _admin: User = Depends(admin_only),
    db: AsyncSession = Depends(get_db),
) -> RewardTierItem:
    if tier_id not in (1, 2, 3, 4):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Уровень должен быть 1, 2, 3 или 4",
        )
    await ensure_default_tiers(db)
    tier = (await db.execute(select(RewardTier).where(RewardTier.tier == tier_id))).scalar_one()
    tier.min_spent_uzs = payload.min_spent_uzs
    tier.title = payload.title.strip()
    tier.drinks_description = payload.drinks_description.strip()
    await db.commit()
    await db.refresh(tier)
    return RewardTierItem(
        tier=tier.tier,
        min_spent_uzs=tier.min_spent_uzs,
        title=tier.title,
        drinks_description=tier.drinks_description,
    )


@router.post(
    "/broadcast",
    response_model=BroadcastAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def start_broadcast(
    text: str = Form(default=""),
    image: UploadFile | None = File(default=None),
    admin: User = Depends(staff_manager),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> BroadcastAcceptedResponse:
    clean_text = text.strip()
    image_bytes: bytes | None = None
    image_filename: str | None = None

    if image is not None and image.filename:
        if image.content_type and not image.content_type.startswith("image/"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Можно загрузить только изображение",
            )
        image_bytes = await image.read()
        if len(image_bytes) > MAX_IMAGE_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="Размер изображения не должен превышать 8 МБ",
            )
        if len(image_bytes) == 0:
            image_bytes = None
        else:
            image_filename = image.filename

    if not clean_text and not image_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Введите текст рассылки или прикрепите изображение",
        )

    if image_bytes and len(clean_text) > 1024:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Подпись к изображению в Telegram не может быть длиннее 1024 символов",
        )

    if not image_bytes and len(clean_text) > 4096:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Текст сообщения в Telegram не может быть длиннее 4096 символов",
        )

    broadcast = Broadcast(
        admin_id=admin.id,
        text=clean_text,
        has_image=bool(image_bytes),
        status="sending",
    )
    db.add(broadcast)
    await db.commit()
    await db.refresh(broadcast)

    task = asyncio.create_task(
        run_broadcast(
            bot=get_bot(),
            session_maker=async_session_maker,
            broadcast_id=broadcast.id,
            admin_telegram_id=admin.telegram_id,
            text=clean_text,
            image_bytes=image_bytes,
            image_filename=image_filename,
            webapp_url=settings.webapp_url,
        )
    )
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)

    return BroadcastAcceptedResponse()


@router.get("/broadcasts", response_model=BroadcastsPageResponse)
async def list_broadcasts(
    limit: int = Query(default=7, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    _admin: User = Depends(staff_manager),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> BroadcastsPageResponse:
    conditions = [Broadcast.status != "deleting"]

    if date_from is not None:
        start_utc = datetime(
            date_from.year, date_from.month, date_from.day, 0, 0, 0, tzinfo=settings.tz
        ).astimezone(timezone.utc)
        conditions.append(Broadcast.created_at >= start_utc)

    if date_to is not None:
        end_utc = (
            datetime(date_to.year, date_to.month, date_to.day, 0, 0, 0, tzinfo=settings.tz)
            + timedelta(days=1)
        ).astimezone(timezone.utc)
        conditions.append(Broadcast.created_at < end_utc)

    total = (
        await db.execute(select(func.count(Broadcast.id)).where(*conditions))
    ).scalar_one()

    author_user = aliased(User)
    rows = (
        await db.execute(
            select(Broadcast, author_user)
            .outerjoin(author_user, Broadcast.admin_id == author_user.id)
            .where(*conditions)
            .order_by(Broadcast.created_at.desc(), Broadcast.id.desc())
            .limit(limit)
            .offset(offset)
        )
    ).all()

    items: list[BroadcastItem] = []
    for b, author in rows:
        if author is not None:
            author_name = author.barista_name or _display_name(author)
        else:
            author_name = "Система"
        items.append(
            BroadcastItem(
                id=b.id,
                author_name=author_name,
                source_slot=b.source_slot,
                text=b.text,
                has_image=b.has_image,
                delivered_count=b.delivered_count,
                blocked_count=b.blocked_count,
                clicks_count=b.clicks_count,
                status=b.status,
                created_at=b.created_at,
                updated_at=b.updated_at,
            )
        )

    return BroadcastsPageResponse(
        total=total,
        limit=limit,
        offset=offset,
        items=items,
    )


@router.get("/broadcasts/slots", response_model=list[AutoBroadcastSlotItem])
async def get_broadcast_slots(
    _actor: User = Depends(staff_manager),
    db: AsyncSession = Depends(get_db),
) -> list[AutoBroadcastSlotItem]:
    await ensure_default_slots(db)
    author_user = aliased(User)
    rows = (
        await db.execute(
            select(AutoBroadcastSlot, author_user)
            .outerjoin(author_user, AutoBroadcastSlot.updated_by == author_user.id)
            .order_by(AutoBroadcastSlot.slot_time.asc())
        )
    ).all()
    return [
        AutoBroadcastSlotItem(
            slot_time=s.slot_time,
            text=s.text,
            has_image=bool(s.image_file_id),
            is_enabled=s.is_enabled,
            updated_by_name=(author.barista_name or _display_name(author)) if author else None,
            updated_at=s.updated_at,
        )
        for s, author in rows
    ]


@router.put("/broadcasts/slots/{slot_time}", response_model=AutoBroadcastSlotItem)
async def update_broadcast_slot(
    slot_time: str,
    text: str = Form(default=""),
    is_enabled: bool = Form(default=False),
    clear_image: bool = Form(default=False),
    image: UploadFile | None = File(default=None),
    actor: User = Depends(staff_manager),
    db: AsyncSession = Depends(get_db),
) -> AutoBroadcastSlotItem:
    if slot_time not in DEFAULT_SLOTS:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Доступны только слоты 08:00, 12:00 и 18:00",
        )

    await ensure_default_slots(db)
    slot = (
        await db.execute(
            select(AutoBroadcastSlot).where(AutoBroadcastSlot.slot_time == slot_time)
        )
    ).scalar_one()

    clean_text = text.strip()
    new_file_id = None if clear_image else slot.image_file_id

    if image is not None and image.filename:
        if image.content_type and not image.content_type.startswith("image/"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Можно загрузить только изображение",
            )
        image_bytes = await image.read()
        if len(image_bytes) > MAX_IMAGE_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="Размер изображения не должен превышать 8 МБ",
            )
        if image_bytes:
            bot = get_bot()
            if bot is None:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Бот не настроен — невозможно сохранить фото для слота",
                )
            try:
                preview_msg = await bot.send_photo(
                    chat_id=actor.telegram_id,
                    photo=BufferedInputFile(image_bytes, filename=image.filename),
                    caption=f"Фото сохранено для авто-слота {slot_time}",
                )
                if preview_msg.photo:
                    new_file_id = preview_msg.photo[-1].file_id
            except Exception as exc:
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail="Не удалось загрузить фото в Telegram. Убедитесь, что бот не заблокирован.",
                ) from exc

    if new_file_id and len(clean_text) > 1024:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Подпись к фото не может быть длиннее 1024 символов",
        )
    if not new_file_id and len(clean_text) > 4096:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Текст не может быть длиннее 4096 символов",
        )
    if is_enabled and not clean_text and not new_file_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Чтобы включить слот, добавьте текст или фото",
        )

    slot.text = clean_text
    slot.image_file_id = new_file_id
    slot.is_enabled = is_enabled
    slot.updated_by = actor.id
    slot.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(slot)

    return AutoBroadcastSlotItem(
        slot_time=slot.slot_time,
        text=slot.text,
        has_image=bool(slot.image_file_id),
        is_enabled=slot.is_enabled,
        updated_by_name=actor.barista_name or _display_name(actor),
        updated_at=slot.updated_at,
    )


@router.patch("/broadcasts/{broadcast_id}", response_model=BroadcastItem)
async def update_broadcast(
    broadcast_id: int,
    payload: BroadcastEditRequest,
    admin: User = Depends(admin_only),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> BroadcastItem:
    res = await db.execute(select(Broadcast).where(Broadcast.id == broadcast_id))
    broadcast = res.scalar_one_or_none()
    if broadcast is None or broadcast.status == "deleting":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Рассылка не найдена")

    clean_text = payload.text.strip()
    if not broadcast.has_image and not clean_text:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Текст сообщения не может быть пустым",
        )
    if broadcast.has_image and len(clean_text) > 1024:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Подпись к изображению не может быть длиннее 1024 символов",
        )

    broadcast.text = clean_text
    broadcast.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(broadcast)

    author_name = "Система"
    if broadcast.admin_id is not None:
        author = (
            await db.execute(select(User).where(User.id == broadcast.admin_id))
        ).scalar_one_or_none()
        if author is not None:
            author_name = author.barista_name or _display_name(author)

    task = asyncio.create_task(
        edit_broadcast_messages(
            bot=get_bot(),
            session_maker=async_session_maker,
            broadcast_id=broadcast.id,
            has_image=broadcast.has_image,
            new_text=clean_text,
            admin_telegram_id=admin.telegram_id,
            webapp_url=settings.webapp_url,
        )
    )
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)

    return BroadcastItem(
        id=broadcast.id,
        author_name=author_name,
        source_slot=broadcast.source_slot,
        text=broadcast.text,
        has_image=broadcast.has_image,
        delivered_count=broadcast.delivered_count,
        blocked_count=broadcast.blocked_count,
        clicks_count=broadcast.clicks_count,
        status=broadcast.status,
        created_at=broadcast.created_at,
        updated_at=broadcast.updated_at,
    )


@router.delete(
    "/broadcasts/{broadcast_id}",
    response_model=BroadcastAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def remove_broadcast(
    broadcast_id: int,
    admin: User = Depends(admin_only),
    db: AsyncSession = Depends(get_db),
) -> BroadcastAcceptedResponse:
    res = await db.execute(select(Broadcast).where(Broadcast.id == broadcast_id))
    broadcast = res.scalar_one_or_none()
    if broadcast is None or broadcast.status == "deleting":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Рассылка не найдена")

    broadcast.status = "deleting"
    await db.commit()

    task = asyncio.create_task(
        delete_broadcast_messages(
            bot=get_bot(),
            session_maker=async_session_maker,
            broadcast_id=broadcast.id,
            admin_telegram_id=admin.telegram_id,
        )
    )
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)

    return BroadcastAcceptedResponse(message="Удаление сообщений запущено в фоне")
