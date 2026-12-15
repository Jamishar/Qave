import csv
import io
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Literal
from zoneinfo import ZoneInfo

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Transaction, User

PeriodType = Literal["day", "month", "quarter", "year", "all"]


@dataclass
class DailyRow:
    date: str  # YYYY-MM-DD in local tz
    unique_clients: int
    stamps: int
    redeems: int
    adjust_plus: int = 0
    adjust_minus: int = 0


@dataclass
class PeriodReport:
    period: PeriodType
    label: str
    unique_clients: int
    new_users: int
    stamps: int
    redeems: int
    daily: list[DailyRow]
    adjust_plus: int = 0
    adjust_minus: int = 0


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


MONTH_NAMES_RU = [
    "",
    "Январь",
    "Февраль",
    "Март",
    "Апрель",
    "Май",
    "Июнь",
    "Июль",
    "Август",
    "Сентябрь",
    "Октябрь",
    "Ноябрь",
    "Декабрь",
]

QUARTER_LABELS_RU = {
    1: "Q1 (Янв–Мар)",
    2: "Q2 (Апр–Июн)",
    3: "Q3 (Июл–Сен)",
    4: "Q4 (Окт–Дек)",
}


def resolve_period_bounds(
    period: PeriodType,
    target_date: date | None,
    tz: ZoneInfo,
    now_utc: datetime | None = None,
    year: int | None = None,
    month: int | None = None,
    quarter: int | None = None,
) -> tuple[datetime | None, datetime | None, str]:
    now_local = (_as_utc(now_utc) if now_utc else datetime.now(timezone.utc)).astimezone(tz)

    if period == "day":
        chosen = target_date or now_local.date()
        start_local = datetime(chosen.year, chosen.month, chosen.day, 0, 0, 0, tzinfo=tz)
        end_local = start_local + timedelta(days=1)
        return (
            start_local.astimezone(timezone.utc),
            end_local.astimezone(timezone.utc),
            chosen.strftime("%d.%m.%Y"),
        )

    if period == "month":
        y = year or now_local.year
        m = month or now_local.month
        start_local = datetime(y, m, 1, 0, 0, 0, tzinfo=tz)
        end_local = (
            datetime(y + 1, 1, 1, 0, 0, 0, tzinfo=tz)
            if m == 12
            else datetime(y, m + 1, 1, 0, 0, 0, tzinfo=tz)
        )
        return (
            start_local.astimezone(timezone.utc),
            end_local.astimezone(timezone.utc),
            f"{MONTH_NAMES_RU[m]} {y}",
        )

    if period == "quarter":
        y = year or now_local.year
        q = quarter or ((now_local.month - 1) // 3 + 1)
        first_month = (q - 1) * 3 + 1
        start_local = datetime(y, first_month, 1, 0, 0, 0, tzinfo=tz)
        end_local = (
            datetime(y + 1, 1, 1, 0, 0, 0, tzinfo=tz)
            if q == 4
            else datetime(y, first_month + 3, 1, 0, 0, 0, tzinfo=tz)
        )
        return (
            start_local.astimezone(timezone.utc),
            end_local.astimezone(timezone.utc),
            f"{QUARTER_LABELS_RU[q]} {y}",
        )

    if period == "year":
        y = year or now_local.year
        start_local = datetime(y, 1, 1, 0, 0, 0, tzinfo=tz)
        end_local = datetime(y + 1, 1, 1, 0, 0, 0, tzinfo=tz)
        return (
            start_local.astimezone(timezone.utc),
            end_local.astimezone(timezone.utc),
            f"Год {y}",
        )

    return None, None, "За всё время"


async def build_period_report(
    db: AsyncSession,
    period: PeriodType,
    target_date: date | None,
    tz: ZoneInfo,
    now_utc: datetime | None = None,
    year: int | None = None,
    month: int | None = None,
    quarter: int | None = None,
) -> PeriodReport:
    start_utc, end_utc, label = resolve_period_bounds(
        period,
        target_date,
        tz,
        now_utc=now_utc,
        year=year,
        month=month,
        quarter=quarter,
    )

    tx_stmt = select(Transaction.client_id, Transaction.action, Transaction.created_at)
    if start_utc is not None:
        tx_stmt = tx_stmt.where(Transaction.created_at >= start_utc)
    if end_utc is not None:
        tx_stmt = tx_stmt.where(Transaction.created_at < end_utc)

    tx_rows = (await db.execute(tx_stmt)).all()

    users_stmt = select(func.count(User.id))
    if start_utc is not None:
        users_stmt = users_stmt.where(User.created_at >= start_utc)
    if end_utc is not None:
        users_stmt = users_stmt.where(User.created_at < end_utc)
    new_users = (await db.execute(users_stmt)).scalar_one()

    total_clients: set[int] = set()
    total_stamps = 0
    total_redeems = 0
    total_adjust_plus = 0
    total_adjust_minus = 0

    day_clients: dict[str, set[int]] = defaultdict(set)
    day_stamps: dict[str, int] = defaultdict(int)
    day_redeems: dict[str, int] = defaultdict(int)
    day_adjust_plus: dict[str, int] = defaultdict(int)
    day_adjust_minus: dict[str, int] = defaultdict(int)

    for client_id, action, created_at in tx_rows:
        total_clients.add(client_id)
        local_day = _as_utc(created_at).astimezone(tz).strftime("%Y-%m-%d")
        day_clients[local_day].add(client_id)
        if action == "stamp":
            total_stamps += 1
            day_stamps[local_day] += 1
        elif action == "redeem":
            total_redeems += 1
            day_redeems[local_day] += 1
        elif action == "adjust_plus":
            total_adjust_plus += 1
            day_adjust_plus[local_day] += 1
        elif action == "adjust_minus":
            total_adjust_minus += 1
            day_adjust_minus[local_day] += 1

    daily = [
        DailyRow(
            date=day_key,
            unique_clients=len(day_clients[day_key]),
            stamps=max(0, day_stamps[day_key] + day_adjust_plus[day_key] - day_adjust_minus[day_key]),
            redeems=day_redeems[day_key],
            adjust_plus=day_adjust_plus[day_key],
            adjust_minus=day_adjust_minus[day_key],
        )
        for day_key in sorted(day_clients.keys(), reverse=True)
    ]

    return PeriodReport(
        period=period,
        label=label,
        unique_clients=len(total_clients),
        new_users=new_users,
        stamps=max(0, total_stamps + total_adjust_plus - total_adjust_minus),
        redeems=total_redeems,
        adjust_plus=total_adjust_plus,
        adjust_minus=total_adjust_minus,
        daily=daily,
    )


def build_report_csv(report: PeriodReport) -> bytes:
    buf = io.StringIO()
    buf.write("\ufeff")
    writer = csv.writer(buf, delimiter=";")
    writer.writerow(["Период", report.label])
    writer.writerow([])
    writer.writerow(["Показатель", "Значение"])
    writer.writerow(["Пришло уникальных клиентов", report.unique_clients])
    writer.writerow(["Новых пользователей в боте", report.new_users])
    writer.writerow(["Выдано штампов", report.stamps])
    writer.writerow(["Списано бесплатных кофе", report.redeems])
    writer.writerow(["Корректировки (+ / -)", f"+{report.adjust_plus} / -{report.adjust_minus}"])
    writer.writerow([])
    writer.writerow(
        ["Дата", "Уникальных клиентов", "Выдано штампов", "Списано бесплатных кофе", "Корректировки (+ / -)"]
    )
    for row in report.daily:
        writer.writerow(
            [
                row.date,
                row.unique_clients,
                row.stamps,
                row.redeems,
                f"+{row.adjust_plus} / -{row.adjust_minus}",
            ]
        )
    return buf.getvalue().encode("utf-8")


def _autofit_columns(ws) -> None:
    for col in ws.columns:
        max_len = 0
        col_letter = get_column_letter(col[0].column)
        for cell in col:
            val = "" if cell.value is None else str(cell.value)
            if len(val) > max_len:
                max_len = len(val)
        ws.column_dimensions[col_letter].width = min(max(max_len + 4, 12), 40)


def build_report_xlsx(report: PeriodReport) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Отчёт"

    title_font = Font(bold=True, size=13)
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="5F6B36", end_color="5F6B36", fill_type="solid")

    ws.append(["Отчёт Qave", report.label])
    ws["A1"].font = title_font
    ws["B1"].font = Font(bold=True, size=11)
    ws.append([])

    ws.append(["Показатель", "Значение"])
    for cell in ws[3]:
        cell.font = header_font
        cell.fill = header_fill

    summary_rows = [
        ("Пришло уникальных клиентов", report.unique_clients),
        ("Новых пользователей в боте", report.new_users),
        ("Выдано штампов", report.stamps),
        ("Списано бесплатных кофе", report.redeems),
        ("Корректировки (+ / −)", f"+{report.adjust_plus} / -{report.adjust_minus}"),
    ]
    for label, val in summary_rows:
        ws.append([label, val])
        ws.cell(row=ws.max_row, column=2).alignment = Alignment(horizontal="right")

    ws.append([])
    daily_header_row = ws.max_row + 1
    ws.append(
        ["Дата", "Уникальных гостей", "Выдано штампов", "Списано бесплатных кофе", "Корректировки (+ / −)"]
    )
    for cell in ws[daily_header_row]:
        cell.font = header_font
        cell.fill = header_fill

    for row in report.daily:
        ws.append(
            [
                row.date,
                row.unique_clients,
                row.stamps,
                row.redeems,
                f"+{row.adjust_plus} / -{row.adjust_minus}",
            ]
        )
        for col_idx in (2, 3, 4, 5):
            ws.cell(row=ws.max_row, column=col_idx).alignment = Alignment(horizontal="right")

    _autofit_columns(ws)

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
