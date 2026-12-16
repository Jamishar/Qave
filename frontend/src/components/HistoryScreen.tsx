import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import { NewYearCardCorner } from "./NewYearDecor";
import type { ClientHistoryItem } from "../types";

function formatUzs(amount: number): string {
  return `${amount.toLocaleString("ru-RU")} сум`;
}

function formatDateTime(iso: string): string {
  try {
    return new Date(iso).toLocaleString("ru-RU", {
      timeZone: "Asia/Tashkent",
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return iso;
  }
}

function ActionIcon({ action }: { action: ClientHistoryItem["action"] }) {
  if (action === "redeem") {
    return (
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <rect x="3" y="8" width="18" height="4" rx="1" />
        <path d="M12 8v13" />
        <path d="M19 12v7a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2v-7" />
        <path d="M7.5 8a2.5 2.5 0 0 1 0-5C10 3 12 8 12 8" />
        <path d="M16.5 8a2.5 2.5 0 0 0 0-5C14 3 12 8 12 8" />
      </svg>
    );
  }
  if (action === "adjust_plus") {
    return (
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <path d="M12 5v14M5 12h14" />
      </svg>
    );
  }
  if (action === "adjust_minus") {
    return (
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <path d="M5 12h14" />
      </svg>
    );
  }
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path d="M17 8h1a4 4 0 1 1 0 8h-1" />
      <path d="M3 8h14v9a4 4 0 0 1-4 4H7a4 4 0 0 1-4-4Z" />
      <path d="M6 2v2M10 2v2M14 2v2" />
    </svg>
  );
}

export function HistoryScreen() {
  const [items, setItems] = useState<ClientHistoryItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadHistory = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.getHistory();
      setItems(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось загрузить историю");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadHistory();
  }, [loadHistory]);

  return (
    <section className="card history-card">
      <NewYearCardCorner />

      <div className="profile-section-head">
        <div>
          <div className="eyebrow">Журнал</div>
          <h2 className="card-title">История операций</h2>
        </div>
        <button
          type="button"
          className="btn btn-secondary btn-sm"
          disabled={loading}
          onClick={() => void loadHistory()}
        >
          {loading ? "..." : "Обновить"}
        </button>
      </div>

      {error && <div className="alert alert-error">{error}</div>}

      {loading && items.length === 0 ? (
        <p className="muted">Загружаем историю...</p>
      ) : items.length === 0 ? (
        <div className="history-empty">
          <div className="history-empty-icon" aria-hidden="true">
            <ActionIcon action="stamp" />
          </div>
          <p className="muted" style={{ maxWidth: 250 }}>
            Пока нет операций — покажите QR бариста при первой покупке.
          </p>
        </div>
      ) : (
        <div className="history-list">
          {items.map((item) => {
            let iconClass = "";
            let title = "+1 штамп";
            let right = item.amount_uzs > 0 ? `+${formatUzs(item.amount_uzs)}` : "";
            let amountClass = "";

            if (item.action === "redeem") {
              iconClass = "redeem";
              title = "Подарок использован";
              right = "Подарок";
              amountClass = "redeem";
            } else if (item.action === "adjust_plus") {
              title = "+1 штамп · корректировка";
              right = "";
            } else if (item.action === "adjust_minus") {
              iconClass = "adjust-minus";
              title = "−1 штамп · корректировка";
              right = "";
            }

            return (
              <div key={item.id} className="history-item">
                <div className={`history-icon ${iconClass}`}>
                  <ActionIcon action={item.action} />
                </div>
                <div className="history-body">
                  <div className="history-title">{title}</div>
                  <div className="history-date">{formatDateTime(item.created_at)}</div>
                </div>
                {right && <div className={`history-amount ${amountClass}`}>{right}</div>}
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
