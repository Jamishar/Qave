import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { ShiftAction, ShiftSummary } from "../types";

const ACTION_LABELS: Record<ShiftAction, { text: string; badgeClass: string }> = {
  stamp: { text: "+1 штамп", badgeClass: "" },
  redeem: { text: "Бесплатный кофе", badgeClass: "gold" },
  adjust_plus: { text: "Правка +1", badgeClass: "" },
  adjust_minus: { text: "Правка −1", badgeClass: "" },
};

function formatTime(iso: string): string {
  try {
    return new Date(iso).toLocaleTimeString("ru-RU", {
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return "";
  }
}

export function AdminShift() {
  const [shift, setShift] = useState<ShiftSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [query, setQuery] = useState("");
  const [adjusting, setAdjusting] = useState(false);
  const [adjustMsg, setAdjustMsg] = useState<string | null>(null);
  const [adjustErr, setAdjustErr] = useState<string | null>(null);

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

  const handleAdjust = async (delta: 1 | -1) => {
    const clean = query.trim();
    if (!clean) return;
    const actionLabel = delta === 1 ? "добавить +1 штамп" : "списать −1 штамп";
    if (!window.confirm(`Клиент «${clean}»: ${actionLabel}?`)) {
      return;
    }
    setAdjusting(true);
    setAdjustMsg(null);
    setAdjustErr(null);
    try {
      const res = await api.adjustStamps(clean, delta);
      setAdjustMsg(
        `${res.client_label}: теперь ${res.stamps_count} штамп(ов), бесплатных кофе: ${res.free_coffees}`
      );
      setQuery("");
      await loadShift();
    } catch (err) {
      setAdjustErr(err instanceof Error ? err.message : "Не удалось изменить штампы");
    } finally {
      setAdjusting(false);
    }
  };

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

        <div style={{ display: "flex", gap: 8, marginTop: 10 }}>
          <button
            type="button"
            className="btn btn-primary"
            style={{ flex: 1 }}
            disabled={adjusting || !query.trim()}
            onClick={() => void handleAdjust(1)}
          >
            +1 штамп
          </button>
          <button
            type="button"
            className="btn btn-secondary"
            style={{ flex: 1 }}
            disabled={adjusting || !query.trim()}
            onClick={() => void handleAdjust(-1)}
          >
            −1 штамп
          </button>
        </div>
      </section>

      <section className="card">
        <h2 className="card-title">Лента операций за сегодня</h2>
        {loading && !shift ? (
          <p className="muted">Загружаем...</p>
        ) : !shift || shift.transactions.length === 0 ? (
          <p className="muted">Сегодня операций ещё не было.</p>
        ) : (
          <div className="list">
            {shift.transactions.map((tx) => {
              const badge = ACTION_LABELS[tx.action];
              return (
                <div key={tx.id} className="list-item">
                  <div>
                    <div style={{ fontWeight: 700, display: "flex", alignItems: "center", gap: 6 }}>
                      <span>{tx.client_label}</span>
                      <span className={`mini-badge ${badge.badgeClass}`}>{badge.text}</span>
                    </div>
                    <div className="muted">
                      {formatTime(tx.created_at)} · {tx.barista_name}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>
    </>
  );
}
