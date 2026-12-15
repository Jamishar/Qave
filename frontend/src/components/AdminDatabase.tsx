import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type {
  AdminReport,
  AdminUserItem,
  AdminUsersPage,
  ClientFilter,
  ReportPeriod,
} from "../types";

const PAGE_SIZE = 50;

const PERIODS: { id: ReportPeriod; label: string }[] = [
  { id: "day", label: "День" },
  { id: "month", label: "Месяц" },
  { id: "quarter", label: "Квартал" },
  { id: "year", label: "Год" },
  { id: "all", label: "Всё время" },
];

const CLIENT_FILTERS: { id: ClientFilter; label: string }[] = [
  { id: "all", label: "Все" },
  { id: "free", label: "🎁 Есть кофе" },
  { id: "inactive", label: "😴 Спят 14+ дн." },
  { id: "blocked", label: "Блок" },
];

const MONTHS_RU = [
  { value: 1, label: "Январь" },
  { value: 2, label: "Февраль" },
  { value: 3, label: "Март" },
  { value: 4, label: "Апрель" },
  { value: 5, label: "Май" },
  { value: 6, label: "Июнь" },
  { value: 7, label: "Июль" },
  { value: 8, label: "Август" },
  { value: 9, label: "Сентябрь" },
  { value: 10, label: "Октябрь" },
  { value: 11, label: "Ноябрь" },
  { value: 12, label: "Декабрь" },
];

const QUARTERS_RU = [
  { value: 1, label: "Q1 (Янв–Мар)" },
  { value: 2, label: "Q2 (Апр–Июн)" },
  { value: 3, label: "Q3 (Июл–Сен)" },
  { value: 4, label: "Q4 (Окт–Дек)" },
];

function getAvailableYears(): number[] {
  const currentYear = new Date().getFullYear();
  const years: number[] = [];
  for (let y = currentYear; y >= currentYear - 3; y -= 1) {
    years.push(y);
  }
  return years;
}

type SubTab = "reports" | "clients";

function getTodayIso(): string {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

function formatIsoDate(iso: string): string {
  const [y, m, d] = iso.split("-");
  if (!y || !m || !d) return iso;
  return `${d}.${m}.${y.slice(2)}`;
}

function formatRelativeDate(iso: string | null): string {
  if (!iso) return "Ещё не был(а)";
  const dt = new Date(iso);
  const diffDays = Math.floor((Date.now() - dt.getTime()) / (1000 * 60 * 60 * 24));
  if (diffDays <= 0) return "Сегодня";
  if (diffDays === 1) return "Вчера";
  return `${diffDays} дн. назад`;
}

function getDisplayName(u: AdminUserItem): string {
  const full = [u.first_name, u.last_name].filter(Boolean).join(" ").trim();
  if (full) return full;
  if (u.barista_name) return u.barista_name;
  if (u.username) return `@${u.username}`;
  return `Клиент #${u.id}`;
}

interface Props {
  onBack: () => void;
}

export function AdminDatabase({ onBack }: Props) {
  const [subTab, setSubTab] = useState<SubTab>("reports");

  // Отчёты по периодам
  const now = new Date();
  const [period, setPeriod] = useState<ReportPeriod>("month");
  const [selectedDate, setSelectedDate] = useState<string>(getTodayIso);
  const [selectedYear, setSelectedYear] = useState<number>(now.getFullYear());
  const [selectedMonth, setSelectedMonth] = useState<number>(now.getMonth() + 1);
  const [selectedQuarter, setSelectedQuarter] = useState<number>(
    Math.floor(now.getMonth() / 3) + 1
  );
  const [report, setReport] = useState<AdminReport | null>(null);
  const [loadingReport, setLoadingReport] = useState(true);
  const years = getAvailableYears();

  // Список клиентов
  const [page, setPage] = useState<AdminUsersPage | null>(null);
  const [offset, setOffset] = useState(0);
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState<ClientFilter>("all");
  const [expandedUserId, setExpandedUserId] = useState<number | null>(null);
  const [loadingUsers, setLoadingUsers] = useState(false);

  // Общие состояния
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadReport = useCallback(async () => {
    setLoadingReport(true);
    setError(null);
    try {
      const data = await api.getReport({
        period,
        date: selectedDate,
        year: selectedYear,
        month: selectedMonth,
        quarter: selectedQuarter,
      });
      setReport(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось загрузить отчёт");
    } finally {
      setLoadingReport(false);
    }
  }, [period, selectedDate, selectedYear, selectedMonth, selectedQuarter]);

  const loadUsers = useCallback(async () => {
    setLoadingUsers(true);
    setError(null);
    try {
      const data = await api.getUsers(PAGE_SIZE, offset, search, filter);
      setPage(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось загрузить клиентов");
    } finally {
      setLoadingUsers(false);
    }
  }, [offset, search, filter]);

  useEffect(() => {
    if (subTab === "reports") {
      void loadReport();
    }
  }, [subTab, loadReport]);

  useEffect(() => {
    if (subTab === "clients") {
      const timer = window.setTimeout(() => {
        void loadUsers();
      }, 200);
      return () => window.clearTimeout(timer);
    }
  }, [subTab, loadUsers]);

  const handleExport = async () => {
    setExporting(true);
    setError(null);
    setNotice(null);
    try {
      const res =
        subTab === "reports"
          ? await api.exportReport({
              period,
              date: selectedDate,
              year: selectedYear,
              month: selectedMonth,
              quarter: selectedQuarter,
            })
          : await api.exportUsers();
      setNotice(res.message || "Файл отправлен в чат с ботом");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось выгрузить файл");
    } finally {
      setExporting(false);
    }
  };

  const totalUsers = page?.total ?? 0;
  const from = totalUsers === 0 ? 0 : offset + 1;
  const to = Math.min(offset + PAGE_SIZE, totalUsers);

  return (
    <section className="card">
      <div className="db-header">
        <button type="button" className="btn btn-secondary btn-sm" onClick={onBack}>
          ← Назад
        </button>
        <h2 className="card-title">База данных</h2>
        <button
          type="button"
          className="btn btn-primary btn-sm"
          disabled={exporting}
          onClick={() => void handleExport()}
        >
          {exporting ? "..." : "Выгрузить"}
        </button>
      </div>

      <div className="sub-tabs" role="tablist">
        <button
          type="button"
          role="tab"
          aria-selected={subTab === "reports"}
          className={`sub-tab ${subTab === "reports" ? "active" : ""}`}
          onClick={() => {
            setSubTab("reports");
            setNotice(null);
          }}
        >
          Отчёты
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={subTab === "clients"}
          className={`sub-tab ${subTab === "clients" ? "active" : ""}`}
          onClick={() => {
            setSubTab("clients");
            setNotice(null);
          }}
        >
          Клиенты
        </button>
      </div>

      {notice && <div className="alert alert-success">{notice}</div>}
      {error && <div className="alert alert-error">{error}</div>}

      {subTab === "reports" ? (
        <>
          <div className="chip-row">
            {PERIODS.map((item) => (
              <button
                key={item.id}
                type="button"
                className={`chip ${period === item.id ? "active" : ""}`}
                onClick={() => {
                  setPeriod(item.id);
                  setNotice(null);
                }}
              >
                {item.label}
              </button>
            ))}
          </div>

          {period === "day" && (
            <label className="field-label">
              Выберите дату
              <input
                type="date"
                className="input"
                value={selectedDate}
                max={getTodayIso()}
                onChange={(e) => setSelectedDate(e.target.value)}
              />
            </label>
          )}

          {period === "month" && (
            <div className="period-pickers">
              <label className="field-label">
                Месяц
                <select
                  className="input"
                  value={selectedMonth}
                  onChange={(e) => setSelectedMonth(Number(e.target.value))}
                >
                  {MONTHS_RU.map((m) => (
                    <option key={m.value} value={m.value}>
                      {m.label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="field-label">
                Год
                <select
                  className="input"
                  value={selectedYear}
                  onChange={(e) => setSelectedYear(Number(e.target.value))}
                >
                  {years.map((y) => (
                    <option key={y} value={y}>
                      {y}
                    </option>
                  ))}
                </select>
              </label>
            </div>
          )}

          {period === "quarter" && (
            <div className="period-pickers">
              <label className="field-label">
                Квартал
                <select
                  className="input"
                  value={selectedQuarter}
                  onChange={(e) => setSelectedQuarter(Number(e.target.value))}
                >
                  {QUARTERS_RU.map((q) => (
                    <option key={q.value} value={q.value}>
                      {q.label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="field-label">
                Год
                <select
                  className="input"
                  value={selectedYear}
                  onChange={(e) => setSelectedYear(Number(e.target.value))}
                >
                  {years.map((y) => (
                    <option key={y} value={y}>
                      {y}
                    </option>
                  ))}
                </select>
              </label>
            </div>
          )}

          {period === "year" && (
            <label className="field-label">
              Выберите год
              <select
                className="input"
                value={selectedYear}
                onChange={(e) => setSelectedYear(Number(e.target.value))}
              >
                {years.map((y) => (
                  <option key={y} value={y}>
                    {y}
                  </option>
                ))}
              </select>
            </label>
          )}

          {loadingReport ? (
            <p className="muted">Считаем показатели...</p>
          ) : report ? (
            <>
              <p className="muted">Период: <b>{report.label}</b></p>

              <div className="stats-grid">
                <div className="stat-tile">
                  <span className="stat-label">Пришло клиентов</span>
                  <span className="stat-value">{report.unique_clients}</span>
                </div>
                <div className="stat-tile">
                  <span className="stat-label">Новых в боте</span>
                  <span className="stat-value">{report.new_users}</span>
                </div>
                <div className="stat-tile">
                  <span className="stat-label">Выдано штампов</span>
                  <span className="stat-value">{report.stamps}</span>
                </div>
                <div className="stat-tile">
                  <span className="stat-label">Бесплатных кофе</span>
                  <span className="stat-value">{report.redeems}</span>
                </div>
                <div className="stat-tile" style={{ gridColumn: "1 / -1" }}>
                  <span className="stat-label">Корректировки (+ / −)</span>
                  <span className="stat-value">
                    +{report.adjust_plus} / −{report.adjust_minus}
                  </span>
                </div>
              </div>

              {report.daily.length > 0 ? (
                <div className="report-table-wrap">
                  <table className="report-table">
                    <thead>
                      <tr>
                        <th>Дата</th>
                        <th>Гостей</th>
                        <th>Штампов</th>
                        <th>Беспл.</th>
                        <th>Правки</th>
                      </tr>
                    </thead>
                    <tbody>
                      {report.daily.map((row) => (
                        <tr key={row.date}>
                          <td>{formatIsoDate(row.date)}</td>
                          <td>{row.unique_clients}</td>
                          <td>{row.stamps}</td>
                          <td>{row.redeems}</td>
                          <td>
                            {row.adjust_plus > 0 || row.adjust_minus > 0
                              ? `+${row.adjust_plus}/−${row.adjust_minus}`
                              : "—"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p className="muted">За этот период операций ещё не было.</p>
              )}
            </>
          ) : null}
        </>
      ) : (
        <>
          <input
            type="search"
            className="input"
            placeholder="Поиск по имени или @username..."
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setOffset(0);
            }}
          />

          <div className="chip-row">
            {CLIENT_FILTERS.map((item) => (
              <button
                key={item.id}
                type="button"
                className={`chip ${filter === item.id ? "active" : ""}`}
                onClick={() => {
                  setFilter(item.id);
                  setOffset(0);
                }}
              >
                {item.label}
              </button>
            ))}
          </div>

          <p className="muted">
            {loadingUsers ? "Загружаем..." : `Показано ${from}–${to} из ${totalUsers}`}
          </p>

          {page && page.items.length === 0 ? (
            <p className="muted">Никого не найдено.</p>
          ) : (
            <div className="list">
              {page?.items.map((u) => {
                const expanded = expandedUserId === u.id;
                return (
                  <button
                    key={u.id}
                    type="button"
                    className="client-row"
                    onClick={() => setExpandedUserId(expanded ? null : u.id)}
                  >
                    <div className="client-row-top">
                      <span className="client-name">{getDisplayName(u)}</span>
                      <div className="client-badges">
                        <span className="mini-badge">☕ {u.stamps_count}/6</span>
                        {u.free_coffees > 0 && (
                          <span className="mini-badge gold">🎁 {u.free_coffees}</span>
                        )}
                        {u.is_blocked && <span className="mini-badge danger">Блок</span>}
                      </div>
                    </div>

                    <div className="db-user-meta">
                      {u.username && <span>@{u.username}</span>}
                      <span>• {formatRelativeDate(u.last_visit_at)}</span>
                      <span>• {u.total_stamps} покупок</span>
                    </div>

                    {expanded && (
                      <div className="client-details">
                        <div>
                          Роль:{" "}
                          {u.role === "admin"
                            ? "Админ"
                            : u.role === "director"
                              ? "Директор"
                              : u.role === "manager"
                                ? "Менеджер"
                                : u.role === "barista"
                                  ? "Бармен"
                                  : "Клиент"}
                        </div>
                        {u.created_at && (
                          <div>
                            Регистрация: {new Date(u.created_at).toLocaleDateString("ru-RU")}
                          </div>
                        )}
                        <div>TG ID: {u.telegram_id}</div>
                      </div>
                    )}
                  </button>
                );
              })}
            </div>
          )}

          {totalUsers > PAGE_SIZE && (
            <div className="pagination-row">
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                disabled={offset === 0 || loadingUsers}
                onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
              >
                ← Пред. 50
              </button>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                disabled={offset + PAGE_SIZE >= totalUsers || loadingUsers}
                onClick={() => setOffset(offset + PAGE_SIZE)}
              >
                След. 50 →
              </button>
            </div>
          )}
        </>
      )}
    </section>
  );
}
