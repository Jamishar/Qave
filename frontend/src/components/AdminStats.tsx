import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { AdminStats as AdminStatsData } from "../types";

interface Props {
  onOpenDatabase: () => void;
  onOpenTiers: () => void;
}

export function AdminStats({ onOpenDatabase, onOpenTiers }: Props) {
  const [stats, setStats] = useState<AdminStatsData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setStats(await api.getStats());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось загрузить статистику");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <section className="card">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <div>
          <h2 className="card-title">Сводка за сегодня</h2>
          <p className="muted">С 00:00 по времени Ташкента</p>
        </div>
        <button
          type="button"
          className="btn btn-secondary btn-sm"
          onClick={() => void load()}
          disabled={loading}
        >
          Обновить
        </button>
      </div>

      {error && <div className="alert alert-error">{error}</div>}

      {stats ? (
        <div className="stats-grid">
          <div className="stat-tile">
            <span className="stat-label">Пришло клиентов сегодня</span>
            <span className="stat-value">{stats.today_clients}</span>
          </div>
          <div className="stat-tile">
            <span className="stat-label">Выдано штампов сегодня</span>
            <span className="stat-value">{stats.today_stamps}</span>
          </div>
          <div className="stat-tile">
            <span className="stat-label">Списано подарков сегодня</span>
            <span className="stat-value">{stats.today_redeems}</span>
          </div>
          <div className="stat-tile">
            <span className="stat-label">Корректировки (+ / −)</span>
            <span className="stat-value">
              +{stats.today_adjust_plus} / −{stats.today_adjust_minus}
            </span>
          </div>
        </div>
      ) : (
        <p className="muted">{loading ? "Загружаем..." : "Нет данных"}</p>
      )}

      <button type="button" className="btn btn-primary" onClick={onOpenDatabase}>
        База данных и отчёты
      </button>

      <button type="button" className="btn btn-secondary" onClick={onOpenTiers}>
        Уровни подарков (4)
      </button>
    </section>
  );
}
