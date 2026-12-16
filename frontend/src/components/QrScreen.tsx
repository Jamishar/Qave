import { useCallback, useEffect, useState } from "react";
import { QRCodeSVG } from "qrcode.react";
import { api } from "../api/client";
import { NEW_YEAR_THEME, NewYearQrDecor } from "./NewYearDecor";
import type { UserProfile } from "../types";

const REFRESH_INTERVAL_SEC = 60;

interface Props {
  profile: UserProfile;
  onRefreshProfile: () => Promise<void>;
}

export function QrScreen({ profile, onRefreshProfile }: Props) {
  const [token, setToken] = useState<string | null>(null);
  const [secondsLeft, setSecondsLeft] = useState<number>(REFRESH_INTERVAL_SEC);
  const [loadingQr, setLoadingQr] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const fetchQr = useCallback(async () => {
    setLoadingQr(true);
    setError(null);
    try {
      const res = await api.createQr();
      setToken(res.token);
      setSecondsLeft(REFRESH_INTERVAL_SEC);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось обновить QR-код");
    } finally {
      setLoadingQr(false);
    }
  }, []);

  useEffect(() => {
    void fetchQr();
  }, [fetchQr]);

  useEffect(() => {
    const timer = window.setInterval(() => {
      setSecondsLeft((prev) => {
        if (prev <= 1) {
          void fetchQr();
          void onRefreshProfile();
          return REFRESH_INTERVAL_SEC;
        }
        return prev - 1;
      });
    }, 1000);
    return () => window.clearInterval(timer);
  }, [fetchQr, onRefreshProfile]);

  useEffect(() => {
    const onVisibilityChange = () => {
      if (document.visibilityState === "visible") {
        void fetchQr();
        void onRefreshProfile();
      }
    };
    document.addEventListener("visibilitychange", onVisibilityChange);
    return () => document.removeEventListener("visibilitychange", onVisibilityChange);
  }, [fetchQr, onRefreshProfile]);

  const target = profile.stamps_target || 6;

  return (
    <section className="card qr-box">
      <NewYearQrDecor />
      <div className="eyebrow">{NEW_YEAR_THEME ? "С наступающим" : "Ваш код"}</div>
      <h2 className="card-title">Покажите QR бариста</h2>

      {error && (
        <div className="alert alert-error" style={{ width: "100%" }}>
          {error}
        </div>
      )}

      {token ? (
        <div className="qr-frame">
          <QRCodeSVG value={token} size={220} level="M" />
        </div>
      ) : (
        <p className="muted">{loadingQr ? "Генерируем QR-код..." : "QR-код недоступен"}</p>
      )}

      <p className="muted">
        Обновится автоматически через <b>{secondsLeft}</b> сек.
      </p>

      <button
        type="button"
        className="btn btn-secondary"
        disabled={loadingQr}
        onClick={() => {
          void fetchQr();
          void onRefreshProfile();
        }}
      >
        {loadingQr ? "Обновляем..." : "Обновить вручную"}
      </button>

      <div className="qr-summary-strip">
        <div className="qr-summary-pill">
          <span>Штампы</span>
          <strong>
            {profile.stamps_count}
            <small>/{target}</small>
          </strong>
        </div>
        <div className={`qr-summary-pill ${profile.coupons.length > 0 ? "has-gift" : ""}`}>
          <span>Подарки</span>
          <strong>{profile.coupons.length}</strong>
        </div>
      </div>
    </section>
  );
}
