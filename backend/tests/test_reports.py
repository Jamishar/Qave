import io
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

import pytest
import pytest_asyncio
from openpyxl import load_workbook
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.database import Base
from app.models import Transaction, User
from app.services.reports import build_period_report, build_report_csv, build_report_xlsx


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
async def test_period_reports_day_month_and_all(db_session: AsyncSession):
    tz = ZoneInfo("Asia/Tashkent")
    now = datetime(2026, 12, 7, 10, 0, tzinfo=timezone.utc)  # 15:00 Tashkent

    barista = User(telegram_id=1, role="barista", barista_name="Аня", created_at=datetime(2026, 10, 1, 8, 0, tzinfo=timezone.utc))
    c1 = User(telegram_id=10, role="client", created_at=datetime(2026, 12, 7, 6, 0, tzinfo=timezone.utc))
    c2 = User(telegram_id=11, role="client", created_at=datetime(2026, 11, 15, 6, 0, tzinfo=timezone.utc))
    db_session.add_all([barista, c1, c2])
    await db_session.commit()

    db_session.add_all(
        [
            # 7 дек (Ташкент): 2 штампа + 1 списание + 1 правка -1 + 1 правка +1 => итого 2 штампа
            Transaction(client_id=c1.id, barista_id=barista.id, action="stamp", created_at=datetime(2026, 12, 7, 6, 30, tzinfo=timezone.utc)),
            Transaction(client_id=c1.id, barista_id=barista.id, action="stamp", created_at=datetime(2026, 12, 7, 6, 35, tzinfo=timezone.utc)),
            Transaction(client_id=c1.id, barista_id=barista.id, action="adjust_minus", created_at=datetime(2026, 12, 7, 6, 40, tzinfo=timezone.utc)),
            Transaction(client_id=c1.id, barista_id=barista.id, action="redeem", created_at=datetime(2026, 12, 7, 7, 0, tzinfo=timezone.utc)),
            # 5 дек (Ташкент)
            Transaction(client_id=c2.id, barista_id=barista.id, action="stamp", created_at=datetime(2026, 12, 5, 9, 0, tzinfo=timezone.utc)),
            # 15 нояб (прошлый месяц, но тот же квартал Q4)
            Transaction(client_id=c2.id, barista_id=barista.id, action="stamp", created_at=datetime(2026, 11, 15, 9, 0, tzinfo=timezone.utc)),
        ]
    )
    await db_session.commit()

    day_rep = await build_period_report(db_session, "day", date(2026, 12, 7), tz, now_utc=now)
    assert day_rep.unique_clients == 1
    assert day_rep.stamps == 1
    assert day_rep.redeems == 1
    assert day_rep.adjust_plus == 0
    assert day_rep.adjust_minus == 1
    assert len(day_rep.daily) == 1

    month_rep = await build_period_report(db_session, "month", None, tz, now_utc=now)
    assert month_rep.unique_clients == 2
    assert month_rep.stamps == 2
    assert month_rep.redeems == 1
    assert len(month_rep.daily) == 2

    quarter_rep = await build_period_report(db_session, "quarter", None, tz, now_utc=now, year=2026, quarter=4)
    assert quarter_rep.stamps == 3
    assert len(quarter_rep.daily) == 3

    nov_rep = await build_period_report(db_session, "month", None, tz, now_utc=now, year=2026, month=11)
    assert nov_rep.stamps == 1
    assert nov_rep.label == "Ноябрь 2026"

    prev_year_rep = await build_period_report(db_session, "year", None, tz, now_utc=now, year=2025)
    assert prev_year_rep.stamps == 0
    assert prev_year_rep.label == "Год 2025"

    csv_text = build_report_csv(month_rep).decode("utf-8-sig")
    assert "2026-12-07;1;1;1;+0 / -1" in csv_text
    assert "2026-12-05;1;1;0;+0 / -0" in csv_text

    xlsx_bytes = build_report_xlsx(month_rep)
    wb = load_workbook(io.BytesIO(xlsx_bytes))
    ws = wb["Отчёт"]
    assert ws["A3"].value == "Показатель"
    assert ws["B3"].value == "Значение"
    assert ws["B4"].value == 2
