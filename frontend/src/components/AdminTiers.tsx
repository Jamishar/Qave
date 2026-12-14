import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { RewardTier } from "../types";

interface Props {
  onBack: () => void;
}

export function AdminTiers({ onBack }: Props) {
  const [tiers, setTiers] = useState<RewardTier[]>([]);
  const [loading, setLoading] = useState(true);
  const [savingTier, setSavingTier] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setTiers(await api.getTiers());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось загрузить уровни подарков");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const updateLocal = (tierNum: number, patch: Partial<RewardTier>) => {
    setTiers((prev) =>
      prev.map((item) => (item.tier === tierNum ? { ...item, ...patch } : item))
    );
  };

  const handleSave = async (tierItem: RewardTier) => {
    setSavingTier(tierItem.tier);
    setError(null);
    setNotice(null);
    try {
      const updated = await api.updateTier(tierItem.tier, {
        min_spent_uzs: Math.max(0, Math.round(Number(tierItem.min_spent_uzs) || 0)),
        title: tierItem.title.trim(),
        drinks_description: tierItem.drinks_description.trim(),
      });
      setTiers((prev) => prev.map((t) => (t.tier === updated.tier ? updated : t)));
      setNotice(`Уровень ${updated.tier} («${updated.title}») сохранён.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось сохранить уровень");
    } finally {
      setSavingTier(null);
    }
  };

  return (
    <section className="card">
      <div className="db-header">
        <button type="button" className="btn btn-secondary btn-sm" onClick={onBack}>
          ← Назад
        </button>
        <h2 className="card-title">Уровни подарков</h2>
        <span style={{ width: 64 }} />
      </div>

      <p className="muted">
        На 6-м штампе система сравнивает накопленную за квартал сумму с порогами и выдаёт купон подходящего уровня. Сумма и уровень сбрасываются раз в квартал (1 янв / 1 апр / 1 июл / 1 окт), неиспользованные купоны не сгорают.
      </p>

      {notice && <div className="alert alert-success">{notice}</div>}
      {error && <div className="alert alert-error">{error}</div>}

      {loading ? (
        <p className="muted">Загружаем...</p>
      ) : (
        <div className="list">
          {tiers.map((tierItem) => (
            <div key={tierItem.tier} className="broadcast-card">
              <div style={{ fontWeight: 700, fontSize: 15 }}>Уровень {tierItem.tier}</div>

              <label className="field-label">
                Название уровня
                <input
                  type="text"
                  className="input"
                  maxLength={64}
                  value={tierItem.title}
                  onChange={(e) => updateLocal(tierItem.tier, { title: e.target.value })}
                />
              </label>

              <label className="field-label">
                Порог суммы за квартал (сум)
                <input
                  type="number"
                  min={0}
                  step={10000}
                  className="input"
                  value={tierItem.min_spent_uzs}
                  onChange={(e) =>
                    updateLocal(tierItem.tier, { min_spent_uzs: Number(e.target.value) })
                  }
                />
              </label>

              <label className="field-label">
                Доступные напитки в подарок
                <textarea
                  className="textarea"
                  style={{ minHeight: 72 }}
                  maxLength={500}
                  value={tierItem.drinks_description}
                  onChange={(e) =>
                    updateLocal(tierItem.tier, { drinks_description: e.target.value })
                  }
                />
              </label>

              <button
                type="button"
                className="btn btn-primary btn-sm"
                disabled={savingTier === tierItem.tier || !tierItem.title.trim()}
                onClick={() => void handleSave(tierItem)}
              >
                {savingTier === tierItem.tier ? "Сохраняем..." : "Сохранить уровень"}
              </button>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
