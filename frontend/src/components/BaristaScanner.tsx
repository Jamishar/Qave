import { useState } from "react";
import WebApp from "@twa-dev/sdk";
import { api } from "../api/client";
import type { ActionResult, ScannedClient } from "../types";

export function BaristaScanner() {
  const [activeToken, setActiveToken] = useState<string | null>(null);
  const [client, setClient] = useState<ScannedClient | null>(null);
  const [result, setResult] = useState<ActionResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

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

  const handleAction = async (kind: "stamp" | "redeem") => {
    if (!activeToken) return;
    setBusy(true);
    setError(null);
    try {
      const res =
        kind === "stamp"
          ? await api.addStamp(activeToken)
          : await api.redeemCoffee(activeToken);
      setResult(res);
      setClient(null);
      setActiveToken(null);
      try {
        WebApp.HapticFeedback?.notificationOccurred("success");
      } catch {
        // ignore outside Telegram
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ошибка выполнения операции");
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
      <h2 className="card-title">Сканер бармена</h2>

      {error && <div className="alert alert-error">{error}</div>}

      {result && (
        <div className="alert alert-success">
          <b>Готово!</b>{" "}
          {result.action === "stamp"
            ? result.earned_free_coffee
              ? `Начислен 5-й штамп! Клиенту #${result.client_id} добавлен бесплатный кофе (всего: ${result.free_coffees}).`
              : `Начислен +1 штамп клиенту #${result.client_id} (сейчас ${result.stamps_count} из 5).`
            : `Списан 1 бесплатный кофе у клиента #${result.client_id} (осталось: ${result.free_coffees}).`}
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
              <span className="stat-value">{client.stamps_count} / 5</span>
            </div>
            <div className="stat-tile" style={{ gridColumn: "1 / -1" }}>
              <span className="stat-label">Доступно бесплатных кофе</span>
              <span className="stat-value">{client.free_coffees}</span>
            </div>
          </div>

          <button
            type="button"
            className="btn btn-primary"
            disabled={busy}
            onClick={() => void handleAction("stamp")}
          >
            {busy ? "Сохраняем..." : "+1 штамп"}
          </button>

          <button
            type="button"
            className="btn btn-secondary"
            disabled={busy || client.free_coffees < 1}
            onClick={() => void handleAction("redeem")}
          >
            Списать бесплатный кофе ({client.free_coffees})
          </button>

          <button type="button" className="btn btn-danger" disabled={busy} onClick={reset}>
            Отмена
          </button>
        </div>
      ) : (
        <>
          <p className="muted">
            Отсканируйте QR-код на экране клиента, чтобы начислить +1 штамп или списать бесплатный кофе.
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
