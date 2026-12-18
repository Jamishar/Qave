import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { ShiftAction, ShiftClientDetail, ShiftSummary } from "../types";

const QUICK_ADJUST_AMOUNTS = [0, 25000, 30000, 35000, 40000];

function stampWord(n: number): string {
  if (n % 10 === 1 && n % 100 !== 11) return "штамп";
  if (n % 10 >= 2 && n % 10 <= 4 && !(n % 100 >= 12 && n % 100 <= 14)) return "штампа";
  return "штампов";
}

const ACTION_LABELS: Record<ShiftAction, { text: string; badgeClass: string }> = {
  stamp: { text: "+1 штамп", badgeClass: "" },
  redeem: { text: "Бесплатный кофе", badgeClass: "gold" },
  adjust_plus: { text: "Правка +1", badgeClass: "" },
  adjust_minus: { text: "Правка −1", badgeClass: "" },
};

const ROLE_LABELS: Record<string, string> = {
  client: "Клиент",
  barista: "Бармен",
  manager: "Менеджер",
  director: "Директор",
  admin: "Админ",
};

function formatTime(iso: string): string {
  try {
    return new Date(iso).toLocaleTimeString("ru-RU", {
      timeZone: "Asia/Tashkent",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return "";
  }
}

function formatDate(iso: string | null): string {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleDateString("ru-RU", {
      timeZone: "Asia/Tashkent",
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
    });
  } catch {
    return "—";
  }
}

function formatDateTime(iso: string | null): string {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleString("ru-RU", {
      timeZone: "Asia/Tashkent",
      day: "2-digit",
      month: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return "—";
  }
}

function formatUzs(amount: number): string {
  return `${amount.toLocaleString("ru-RU")} сум`;
}

interface Props {
  onShiftChanged?: () => Promise<void>;
}

export function AdminShift({ onShiftChanged }: Props) {
  const [shift, setShift] = useState<ShiftSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [togglingShift, setTogglingShift] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [query, setQuery] = useState("");
  const [adjustCount, setAdjustCount] = useState("1");
  const [adjustAmount, setAdjustAmount] = useState("0");
  const [adjusting, setAdjusting] = useState(false);
  const [adjustMsg, setAdjustMsg] = useState<string | null>(null);
  const [adjustErr, setAdjustErr] = useState<string | null>(null);

  const [selectedClient, setSelectedClient] = useState<ShiftClientDetail | null>(null);
  const [modalCount, setModalCount] = useState("1");
  const [modalAmount, setModalAmount] = useState("0");
  const [clientLoading, setClientLoading] = useState(false);
  const [clientErr, setClientErr] = useState<string | null>(null);
  const [clientMsg, setClientMsg] = useState<string | null>(null);
  const [clientBusy, setClientBusy] = useState(false);

  const loadShift = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setShift(await api.getShift());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось загрузить данные смены");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadShift();
  }, [loadShift]);

  const handleToggleShift = async () => {
    if (!shift) return;
    const nextOpen = !shift.is_shift_open;
    const msg = nextOpen
      ? "Открыть смену? Бариста смогут начислять штампы и списывать купоны."
      : "Закрыть смену? Сканер бариста будет заблокирован до повторного открытия.";
    if (!window.confirm(msg)) return;

    setTogglingShift(true);
    setError(null);
    try {
      const updated = await api.setShiftStatus(nextOpen);
      setShift(updated);
      if (onShiftChanged) {
        await onShiftChanged();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось изменить статус смены");
    } finally {
      setTogglingShift(false);
    }
  };

  const openClientProfile = async (clientId: number) => {
    setClientLoading(true);
    setClientErr(null);
    setClientMsg(null);
    try {
      const detail = await api.getShiftClient(clientId);
      setSelectedClient(detail);
      setModalCount("1");
      setModalAmount("0");
    } catch (err) {
      setClientErr(err instanceof Error ? err.message : "Не удалось загрузить профиль клиента");
    } finally {
      setClientLoading(false);
    }
  };

  const parsedModalCount = Math.min(20, Math.max(1, Math.round(Number(modalCount) || 1)));
  const parsedAdjustCount = Math.min(20, Math.max(1, Math.round(Number(adjustCount) || 1)));

  const handleModalAdjust = async (delta: 1 | -1) => {
    if (!selectedClient) return;
    const countVal = Number(modalCount);
    const amountVal = Number(modalAmount.replace(/\s+/g, ""));
    if (!Number.isFinite(countVal) || countVal < 1 || countVal > 20) {
      setClientErr("Количество штампов должно быть от 1 до 20");
      return;
    }
    if (!Number.isFinite(amountVal) || amountVal < 0) {
      setClientErr("Введите корректную сумму в сумах");
      return;
    }
    setClientBusy(true);
    setClientErr(null);
    setClientMsg(null);
    try {
      const lookup = String(selectedClient.telegram_id || selectedClient.id);
      const cnt = Math.round(countVal);
      const amt = Math.round(amountVal);
      const res = await api.adjustStamps(lookup, delta, cnt, amt);
      setClientMsg(
        delta === 1
          ? `Добавлено +${cnt} ${stampWord(cnt)} (${res.stamps_count} из ${selectedClient.stamps_target}, подарков: ${res.free_coffees})`
          : `Списано −${cnt} ${stampWord(cnt)} (${res.stamps_count} из ${selectedClient.stamps_target}, подарков: ${res.free_coffees})`
      );
      setModalCount("1");
      setModalAmount("0");
      const [freshClient] = await Promise.all([
        api.getShiftClient(selectedClient.id),
        loadShift(),
      ]);
      setSelectedClient(freshClient);
    } catch (err) {
      setClientErr(err instanceof Error ? err.message : "Не удалось изменить штампы");
    } finally {
      setClientBusy(false);
    }
  };

  const handleAdjust = async (delta: 1 | -1) => {
    const clean = query.trim();
    if (!clean) return;
    const countVal = Number(adjustCount);
    const amountVal = Number(adjustAmount.replace(/\s+/g, ""));
    if (!Number.isFinite(countVal) || countVal < 1 || countVal > 20) {
      setAdjustErr("Количество штампов должно быть от 1 до 20");
      return;
    }
    if (!Number.isFinite(amountVal) || amountVal < 0) {
      setAdjustErr("Введите корректную сумму в сумах");
      return;
    }
    const cnt = Math.round(countVal);
    const amt = Math.round(amountVal);
    const actionLabel =
      delta === 1
        ? `добавить +${cnt} ${stampWord(cnt)}`
        : `списать −${cnt} ${stampWord(cnt)}`;
    const amtText = amt > 0 ? ` (сумма: ${formatUzs(amt)})` : "";
    if (!window.confirm(`Клиент «${clean}»: ${actionLabel}${amtText}?`)) {
      return;
    }
    setAdjusting(true);
    setAdjustMsg(null);
    setAdjustErr(null);
    try {
      const res = await api.adjustStamps(clean, delta, cnt, amt);
      setAdjustMsg(
        `${res.client_label}: теперь ${res.stamps_count} штамп(ов), бесплатных кофе: ${res.free_coffees}`
      );
      setQuery("");
      setAdjustCount("1");
      setAdjustAmount("0");
      await loadShift();
    } catch (err) {
      setAdjustErr(err instanceof Error ? err.message : "Не удалось изменить штампы");
    } finally {
      setAdjusting(false);
    }
  };

  const modalName = selectedClient
    ? [selectedClient.first_name, selectedClient.last_name].filter(Boolean).join(" ").trim() ||
      selectedClient.barista_name ||
      `Клиент #${selectedClient.id}`
    : "";

  const modalInitials = modalName
    .split(/\s+/)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase() || "")
    .join("");

  return (
    <>
      <section className="card">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <div>
            <h2 className="card-title">Смена сегодня</h2>
            <p className="muted">Оперативная сводка с 00:00</p>
          </div>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => void loadShift()}
            disabled={loading}
          >
            Обновить
          </button>
        </div>

        {error && <div className="alert alert-error">{error}</div>}

        {shift && (
          <div
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              gap: 10,
              padding: "10px 12px",
              borderRadius: 12,
              background: shift.is_shift_open ? "rgba(45, 118, 63, 0.1)" : "rgba(180, 35, 24, 0.1)",
              border: `1px solid ${
                shift.is_shift_open ? "rgba(45, 118, 63, 0.32)" : "rgba(180, 35, 24, 0.32)"
              }`,
            }}
          >
            <div>
              <div
                style={{
                  fontWeight: 700,
                  fontSize: 14,
                  color: shift.is_shift_open ? "#1f5c2e" : "#9a1b12",
                }}
              >
                {shift.is_shift_open ? "● Смена открыта" : "○ Смена закрыта"}
              </div>
              {shift.shift_updated_by_name && shift.shift_updated_at && (
                <div className="muted" style={{ fontSize: 11 }}>
                  {shift.shift_updated_by_name} · {formatDateTime(shift.shift_updated_at)}
                </div>
              )}
            </div>
            <button
              type="button"
              className={`btn btn-sm ${shift.is_shift_open ? "btn-danger" : "btn-primary"}`}
              disabled={togglingShift}
              onClick={() => void handleToggleShift()}
            >
              {togglingShift
                ? "..."
                : shift.is_shift_open
                  ? "Закрыть смену"
                  : "Открыть смену"}
            </button>
          </div>
        )}

        {shift ? (
          <div className="stats-grid">
            <div className="stat-tile">
              <span className="stat-label">Штампов за смену</span>
              <span className="stat-value">{shift.today_stamps}</span>
            </div>
            <div className="stat-tile">
              <span className="stat-label">Бесплатных кофе</span>
              <span className="stat-value">{shift.today_redeems}</span>
            </div>
            <div className="stat-tile" style={{ gridColumn: "1 / -1" }}>
              <span className="stat-label">Корректировки за смену (+ / −)</span>
              <span className="stat-value">
                +{shift.today_adjust_plus} / −{shift.today_adjust_minus}
              </span>
            </div>
          </div>
        ) : (
          !error && <p className="muted">Загружаем...</p>
        )}
      </section>

      <section className="card">
        <h2 className="card-title">Корректировка штампов</h2>
        <p className="muted" style={{ marginBottom: 10 }}>
          Если бармен ошибся или забыл пробить штамп. Все правки пишутся в журнал.
        </p>

        {adjustErr && <div className="alert alert-error">{adjustErr}</div>}
        {adjustMsg && <div className="alert alert-success">{adjustMsg}</div>}

        <label className="field-label">
          Клиент (@username или Telegram ID)
          <input
            type="text"
            className="input"
            maxLength={64}
            placeholder="Например, @ivan или 123456789"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </label>

        <div className="profile-meta-grid" style={{ marginTop: 10 }}>
          <label className="field-label">
            Количество
            <input
              type="number"
              inputMode="numeric"
              min={1}
              max={20}
              className="input"
              value={adjustCount}
              onChange={(e) => setAdjustCount(e.target.value)}
            />
          </label>
          <label className="field-label">
            Сумма (сум)
            <input
              type="number"
              inputMode="numeric"
              min={0}
              step={1000}
              className="input"
              value={adjustAmount}
              onChange={(e) => setAdjustAmount(e.target.value)}
            />
          </label>
        </div>

        <div className="chip-row" style={{ marginTop: 8 }}>
          {QUICK_ADJUST_AMOUNTS.map((val) => (
            <button
              key={val}
              type="button"
              className={`chip ${Number(adjustAmount) === val ? "active" : ""}`}
              onClick={() => setAdjustAmount(String(val))}
            >
              {val === 0 ? "Без суммы" : `${(val / 1000).toFixed(0)}к`}
            </button>
          ))}
        </div>

        <div style={{ display: "flex", gap: 8, marginTop: 10 }}>
          <button
            type="button"
            className="btn btn-primary"
            style={{ flex: 1 }}
            disabled={adjusting || !query.trim()}
            onClick={() => void handleAdjust(1)}
          >
            +{parsedAdjustCount} {stampWord(parsedAdjustCount)}
          </button>
          <button
            type="button"
            className="btn btn-secondary"
            style={{ flex: 1 }}
            disabled={adjusting || !query.trim()}
            onClick={() => void handleAdjust(-1)}
          >
            −{parsedAdjustCount} {stampWord(parsedAdjustCount)}
          </button>
        </div>
      </section>

      <section className="card">
        <div>
          <h2 className="card-title">Лента операций за сегодня</h2>
          <p className="muted">Нажмите на клиента, чтобы открыть его профиль и изменить штампы</p>
        </div>

        {clientErr && !selectedClient && <div className="alert alert-error">{clientErr}</div>}

        {loading && !shift ? (
          <p className="muted">Загружаем...</p>
        ) : !shift || shift.transactions.length === 0 ? (
          <p className="muted">Сегодня операций ещё не было.</p>
        ) : (
          <div className="list">
            {shift.transactions.map((tx) => {
              const badge = ACTION_LABELS[tx.action];
              return (
                <button
                  key={tx.id}
                  type="button"
                  className="shift-tx-row"
                  disabled={clientLoading}
                  onClick={() => void openClientProfile(tx.client_id)}
                >
                  <div className="shift-tx-main">
                    <div className="shift-tx-top">
                      <span className="shift-tx-client">{tx.client_label}</span>
                      <span className={`mini-badge ${badge.badgeClass}`}>{badge.text}</span>
                    </div>
                    <div className="muted">
                      {formatTime(tx.created_at)} · {tx.barista_name}
                      {tx.amount_uzs > 0 ? ` · ${formatUzs(tx.amount_uzs)}` : ""}
                    </div>
                  </div>
                  <span className="shift-tx-arrow" aria-hidden="true">
                    ›
                  </span>
                </button>
              );
            })}
          </div>
        )}
      </section>

      {selectedClient && (
        <div
          className="modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-label="Профиль клиента"
          onClick={() => setSelectedClient(null)}
        >
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="modal-head">
              <div className="profile-head">
                <div className="profile-avatar" aria-hidden="true">
                  {modalInitials || "Q"}
                </div>
                <div>
                  <div className="profile-name" style={{ fontSize: 18 }}>
                    {modalName}
                  </div>
                  <div className="muted">
                    {selectedClient.username ? `@${selectedClient.username}` : "Без username"} ·{" "}
                    {ROLE_LABELS[selectedClient.role] || selectedClient.role}
                  </div>
                </div>
              </div>
              <button
                type="button"
                className="modal-close-btn"
                aria-label="Закрыть"
                onClick={() => setSelectedClient(null)}
              >
                ✕
              </button>
            </div>

            {clientErr && <div className="alert alert-error">{clientErr}</div>}
            {clientMsg && <div className="alert alert-success">{clientMsg}</div>}

            <div className="stats-grid">
              <div className="stat-tile">
                <span className="stat-label">Штампы</span>
                <span className="stat-value">
                  {selectedClient.stamps_count} / {selectedClient.stamps_target}
                </span>
              </div>
              <div className="stat-tile">
                <span className="stat-label">Подарков</span>
                <span className="stat-value">{selectedClient.free_coffees}</span>
              </div>
              <div className="stat-tile" style={{ gridColumn: "1 / -1" }}>
                <span className="stat-label">Потрачено за квартал</span>
                <span className="stat-value" style={{ fontSize: 22 }}>
                  {formatUzs(selectedClient.current_cycle_spent_uzs)}
                </span>
              </div>
            </div>

            <div className="profile-meta-grid">
              <div className="profile-meta-tile">
                <span className="profile-meta-label">Telegram ID</span>
                <span className="profile-meta-val">{selectedClient.telegram_id}</span>
              </div>
              <div className="profile-meta-tile">
                <span className="profile-meta-label">Всего штампов</span>
                <span className="profile-meta-val">{selectedClient.total_stamps}</span>
              </div>
              <div className="profile-meta-tile">
                <span className="profile-meta-label">Регистрация</span>
                <span className="profile-meta-val">{formatDate(selectedClient.created_at)}</span>
              </div>
              <div className="profile-meta-tile">
                <span className="profile-meta-label">Последний визит</span>
                <span className="profile-meta-val">
                  {formatDateTime(selectedClient.last_visit_at)}
                </span>
              </div>
            </div>

            {selectedClient.coupons.length > 0 && (
              <div className="list">
                {selectedClient.coupons.map((c) => (
                  <div key={c.id} className="coupon-card">
                    <div style={{ fontWeight: 700, fontSize: 13 }}>
                      🎁 Уровень {c.tier} · {c.title}
                    </div>
                    <div className="muted" style={{ fontSize: 12 }}>
                      {c.drinks_description}
                    </div>
                  </div>
                ))}
              </div>
            )}

            <div className="profile-meta-grid">
              <label className="field-label">
                Количество
                <input
                  type="number"
                  inputMode="numeric"
                  min={1}
                  max={20}
                  className="input"
                  value={modalCount}
                  onChange={(e) => setModalCount(e.target.value)}
                />
              </label>
              <label className="field-label">
                Сумма (сум)
                <input
                  type="number"
                  inputMode="numeric"
                  min={0}
                  step={1000}
                  className="input"
                  value={modalAmount}
                  onChange={(e) => setModalAmount(e.target.value)}
                />
              </label>
            </div>

            <div style={{ display: "flex", gap: 8 }}>
              <button
                type="button"
                className="btn btn-primary"
                style={{ flex: 1 }}
                disabled={clientBusy}
                onClick={() => void handleModalAdjust(1)}
              >
                {clientBusy ? "..." : `+${parsedModalCount} ${stampWord(parsedModalCount)}`}
              </button>
              <button
                type="button"
                className="btn btn-secondary"
                style={{ flex: 1 }}
                disabled={clientBusy || (selectedClient.stamps_count <= 0 && selectedClient.free_coffees <= 0)}
                onClick={() => void handleModalAdjust(-1)}
              >
                {clientBusy ? "..." : `−${parsedModalCount} ${stampWord(parsedModalCount)}`}
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
