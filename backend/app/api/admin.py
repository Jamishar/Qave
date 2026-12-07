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

from app.bot.bot import get_bot
from app.config import Settings, get_settings
from app.database import async_session_maker, get_db
from app.models import Broadcast, InviteToken, Transaction, User
from app.schemas import (
    AdminReportResponse,
    AdminStatsResponse,
    AdminUserItem,
    AdminUsersPageResponse,
    BaristaItem,
    BroadcastAcceptedResponse,
    BroadcastEditRequest,
    BroadcastItem,
    BroadcastsPageResponse,
    DailyReportRow,
    InviteCreateRequest,
    InviteCreateResponse,
    UsersExportResponse,
)
from app.security import require_roles
from app.services.broadcast import (
    delete_broadcast_messages,
    edit_broadcast_messages,
    run_broadcast,
)
from app.services.reports import PeriodType, build_period_report, build_report_xlsx

router = APIRouter(prefix="/api/admin", tags=["admin"])
admin_only = require_roles("admin")

MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB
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

    today_stamps = (
        await db.execute(
            select(func.count(Transaction.id)).where(
                Transaction.action == "stamp",
                Transaction.created_at >= start_of_today_utc,
            )
        )
    ).scalar_one()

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
        daily=[
            DailyReportRow(
                date=row.date,
                unique_clients=row.unique_clients,
                stamps=row.stamps,
                redeems=row.redeems,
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

    role_labels = {"admin": "Админ", "barista": "Бармен", "client": "Клиент"}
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
    admin: User = Depends(admin_only),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[BaristaItem]:
    res = await db.execute(
        select(User)
        .where(User.role.in_(["barista", "admin"]))
        .order_by(case((User.role == "admin", 0), else_=1), User.id.asc())
    )
    staff = res.scalars().all()
    return [
        BaristaItem(
            id=u.id,
            telegram_id=u.telegram_id,
            role=u.role,  # type: ignore[arg-type]
            barista_name=u.barista_name or _display_name(u),
            is_protected=(u.telegram_id in settings.admin_ids or u.id == admin.id),
        )
        for u in staff
    ]


@router.post("/invite", response_model=InviteCreateResponse)
async def create_invite(
    payload: InviteCreateRequest,
    _admin: User = Depends(admin_only),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> InviteCreateResponse:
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
    prefix = "admin" if payload.role == "admin" else "barista"
    invite_url = f"https://t.me/{bot_username}?start={prefix}_{token}"

    return InviteCreateResponse(
        token=token,
        role=payload.role,
        barista_name=barista_name,
        invite_url=invite_url,
        expires_at=expires_at,
    )


@router.delete("/baristas/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def demote_barista(
    user_id: int,
    admin: User = Depends(admin_only),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> None:
    res = await db.execute(select(User).where(User.id == user_id))
    user = res.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Пользователь не найден")
    if user.id == admin.id:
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


@router.post(
    "/broadcast",
    response_model=BroadcastAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def start_broadcast(
    text: str = Form(default=""),
    image: UploadFile | None = File(default=None),
    admin: User = Depends(admin_only),
    db: AsyncSession = Depends(get_db),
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
                detail="Размер изображения не должен превышать 5 МБ",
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
    _admin: User = Depends(admin_only),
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

    rows = (
        await db.execute(
            select(Broadcast)
            .where(*conditions)
            .order_by(Broadcast.created_at.desc(), Broadcast.id.desc())
            .limit(limit)
            .offset(offset)
        )
    ).scalars().all()

    return BroadcastsPageResponse(
        total=total,
        limit=limit,
        offset=offset,
        items=[
            BroadcastItem(
                id=b.id,
                text=b.text,
                has_image=b.has_image,
                delivered_count=b.delivered_count,
                blocked_count=b.blocked_count,
                status=b.status,
                created_at=b.created_at,
                updated_at=b.updated_at,
            )
            for b in rows
        ],
    )


@router.patch("/broadcasts/{broadcast_id}", response_model=BroadcastItem)
async def update_broadcast(
    broadcast_id: int,
    payload: BroadcastEditRequest,
    admin: User = Depends(admin_only),
    db: AsyncSession = Depends(get_db),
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

    task = asyncio.create_task(
        edit_broadcast_messages(
            bot=get_bot(),
            session_maker=async_session_maker,
            broadcast_id=broadcast.id,
            has_image=broadcast.has_image,
            new_text=clean_text,
            admin_telegram_id=admin.telegram_id,
        )
    )
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)

    return BroadcastItem(
        id=broadcast.id,
        text=broadcast.text,
        has_image=broadcast.has_image,
        delivered_count=broadcast.delivered_count,
        blocked_count=broadcast.blocked_count,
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
