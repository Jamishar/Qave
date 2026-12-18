import { useState } from "react";
import WebApp from "@twa-dev/sdk";
import { api } from "../api/client";
import type { ActionResult, ScannedClient } from "../types";

const QUICK_AMOUNTS = [25000, 30000, 35000, 40000, 45000];
const QUICK_COUNTS = [1, 2, 3, 4, 5, 6];

function stampWord(n: number): string {
  if (n % 10 === 1 && n % 100 !== 11) return "штамп";
  if (n % 10 >= 2 && n % 10 <= 4 && !(n % 100 >= 12 && n % 100 <= 14)) return "штампа";
  return "штампов";
}

function formatUzs(amount: number): string {
  return `${amount.toLocaleString("ru-RU")} сум`;
}

interface Props {
  isShiftOpen: boolean;
  onRefreshShift?: () => Promise<void>;
}

export function BaristaScanner({ isShiftOpen, onRefreshShift }: Props) {
  const [activeToken, setActiveToken] = useState<string | null>(null);
  const [client, setClient] = useState<ScannedClient | null>(null);
  const [amountInput, setAmountInput] = useState<string>("30000");
  const [countInput, setCountInput] = useState<string>("1");
  const [result, setResult] = useState<ActionResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!isShiftOpen) {
    return (
      <section className="card">
        <h2 className="card-title">Сканер бариста</h2>
        <div className="alert alert-error">
          <b>Смена закрыта.</b> Начисление штампов и списание купонов сейчас недоступны.
        </div>
        <p className="muted">
          Попросите менеджера, директора или администратора открыть смену в разделе «Смена».
        </p>
        {onRefreshShift && (
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => void onRefreshShift()}
          >
            Проверить статус смены
          </button>
        )}
      </section>
    );
  }

  const handleScannedToken = async (rawToken: string) => {
    const token = rawToken.trim();
    if (!token) return;
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      const scanned = await api.scanQr(token);
      setActiveToken(token);
      setClient(scanned);
      setCountInput("1");
    } catch (err) {
      setClient(null);
      setActiveToken(null);
      setError(err instanceof Error ? err.message : "Не удалось проверить QR-код");
    } finally {
      setBusy(false);
    }
  };

  const openNativeScanner = () => {
    setError(null);
    setResult(null);
    try {
      if (typeof WebApp.showScanQrPopup === "function") {
        WebApp.showScanQrPopup(
          { text: "Наведите камеру на QR-код клиента" },
          (scannedText) => {
            if (scannedText) {
              WebApp.closeScanQrPopup();
              void handleScannedToken(scannedText);
              return true;
            }
            return;
          }
        );
      } else {
        setError("Нативный сканер доступен только внутри Telegram на телефоне.");
      }
    } catch {
      setError("Не удалось открыть сканер Telegram. Попробуйте обновить приложение.");
    }
  };

  const parsedCount = Math.min(20, Math.max(1, Math.round(Number(countInput) || 1)));

  const handleStamp = async () => {
    if (!activeToken) return;
    const parsed = Number(amountInput.replace(/\s+/g, ""));
    if (!Number.isFinite(parsed) || parsed < 0) {
      setError("Введите корректную сумму покупки в сумах");
      return;
    }
    const rawCount = Number(countInput);
    if (!Number.isFinite(rawCount) || rawCount < 1 || rawCount > 20) {
      setError("Количество штампов должно быть от 1 до 20");
      return;
    }

    setBusy(true);
    setError(null);
    try {
      const res = await api.addStamp(activeToken, Math.round(parsed), Math.round(rawCount));
      setResult(res);
      setClient(null);
      setActiveToken(null);
      setCountInput("1");
      try {
        WebApp.HapticFeedback?.notificationOccurred("success");
      } catch {
        // ignore
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ошибка начисления штампа");
    } finally {
      setBusy(false);
    }
  };

  const handleRedeem = async (couponId: number) => {
    if (!activeToken) return;
    setBusy(true);
    setError(null);
    try {
      const res = await api.redeemCoffee(activeToken, couponId);
      setResult(res);
      setClient(null);
      setActiveToken(null);
      try {
        WebApp.HapticFeedback?.notificationOccurred("success");
      } catch {
        // ignore
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ошибка списания купона");
    } finally {
      setBusy(false);
    }
  };

  const reset = () => {
    setActiveToken(null);
    setClient(null);
    setResult(null);
    setError(null);
  };

  return (
    <section className="card">
      <h2 className="card-title">Сканер бариста</h2>

      {error && <div className="alert alert-error">{error}</div>}

      {result && (
        <div className="alert alert-success">
          <b>Готово!</b>{" "}
          {result.action === "stamp"
            ? result.earned_tier
              ? `Начислено +${result.stamps_added ?? 1} ${stampWord(result.stamps_added ?? 1)}! Клиенту #${result.client_id} выдан купон: Уровень ${result.earned_tier.tier} (${result.earned_tier.title}).`
              : `Начислено +${result.stamps_added ?? 1} ${stampWord(result.stamps_added ?? 1)} клиенту #${result.client_id} (сейчас ${result.stamps_count} из 6).`
            : `Подарочный купон списан у клиента #${result.client_id} (осталось: ${result.free_coffees}).`}
        </div>
      )}

      {client ? (
        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <div className="stats-grid">
            <div className="stat-tile">
              <span className="stat-label">Клиент</span>
              <span className="stat-value">#{client.client_id}</span>
            </div>
            <div className="stat-tile">
              <span className="stat-label">Штампы</span>
              <span className="stat-value">
                {client.stamps_count} / {client.stamps_target}
              </span>
            </div>
            <div className="stat-tile" style={{ gridColumn: "1 / -1" }}>
              <span className="stat-label">Сумма за текущий квартал</span>
              <span className="stat-value" style={{ fontSize: 20 }}>
                {formatUzs(client.current_cycle_spent_uzs)}
              </span>
            </div>
          </div>

          <label className="field-label">
            Сумма покупки (сум)
            <input
              type="number"
              inputMode="numeric"
              min={0}
              step={1000}
              className="input"
              value={amountInput}
              onChange={(e) => setAmountInput(e.target.value)}
            />
          </label>

          <div className="chip-row">
            {QUICK_AMOUNTS.map((val) => (
              <button
                key={val}
                type="button"
                className={`chip ${Number(amountInput) === val ? "active" : ""}`}
                onClick={() => setAmountInput(String(val))}
              >
                {(val / 1000).toFixed(0)}к
              </button>
            ))}
          </div>

          <button
            type="button"
            className="btn btn-primary"
            disabled={busy}
            onClick={() => void handleStamp()}
          >
            {busy ? "Сохраняем..." : `+${parsedCount} ${stampWord(parsedCount)}`}
          </button>

          <label className="field-label">
            Количество штампов (по умолчанию 1)
            <input
              type="number"
              inputMode="numeric"
              min={1}
              max={20}
              className="input"
              value={countInput}
              onChange={(e) => setCountInput(e.target.value)}
            />
          </label>

          <div className="chip-row">
            {QUICK_COUNTS.map((cnt) => (
              <button
                key={cnt}
                type="button"
                className={`chip ${Number(countInput) === cnt ? "active" : ""}`}
                onClick={() => setCountInput(String(cnt))}
              >
                {cnt}
              </button>
            ))}
          </div>

          {client.coupons.length > 0 && (
            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              <div style={{ fontWeight: 700, fontSize: 14 }}>
                Активные купоны ({client.coupons.length}):
              </div>
              {client.coupons.map((coupon) => (
                <div key={coupon.id} className="list-item">
                  <div>
                    <div style={{ fontWeight: 700, fontSize: 14 }}>
                      🎁 Уровень {coupon.tier} · {coupon.title}
                    </div>
                    <div className="muted">{coupon.drinks_description}</div>
                  </div>
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    disabled={busy}
                    onClick={() => void handleRedeem(coupon.id)}
                  >
                    Списать
                  </button>
                </div>
              ))}
            </div>
          )}

          <button type="button" className="btn btn-danger" disabled={busy} onClick={reset}>
            Отмена
          </button>
        </div>
      ) : (
        <>
          <p className="muted">
            Отсканируйте QR-код на экране клиента, чтобы начислить +1 штамп (с суммой чека) или списать подарочный купон.
          </p>

          <button
            type="button"
            className="btn btn-primary"
            disabled={busy}
            onClick={openNativeScanner}
          >
            {busy ? "Проверяем..." : "📷 Сканировать QR"}
          </button>
        </>
      )}
    </section>
  );
}
