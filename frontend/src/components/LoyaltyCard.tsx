import { useCallback, useEffect, useState } from "react";
import { QRCodeSVG } from "qrcode.react";
import { api } from "../api/client";
import type { UserProfile } from "../types";

const REFRESH_INTERVAL_SEC = 60;

interface Props {
  profile: UserProfile;
  onRefreshProfile: () => Promise<void>;
}

export function LoyaltyCard({ profile, onRefreshProfile }: Props) {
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

  return (
    <>
      <section className="card loyalty-hero">
        <div className="hero-head">
          <div>
            <div className="eyebrow">Карта гостя</div>
            <h2 className="card-title">Ваши штампы</h2>
          </div>
          <div className="hero-counter">
            {profile.stamps_count}
            <small>/5</small>
          </div>
        </div>

        <div className="progress-track">
          <div
            className="progress-fill"
            style={{ width: `${Math.min(profile.stamps_count, 5) * 20}%` }}
          />
        </div>

        <div className="stamps-grid" aria-label={`Собрано ${profile.stamps_count} из 5 штампов`}>
          {[0, 1, 2, 3, 4].map((index) => {
            const filled = index < profile.stamps_count;
            return (
              <div key={index} className={`stamp-slot ${filled ? "filled" : ""}`}>
                {filled ? "☕" : index + 1}
              </div>
            );
          })}
        </div>

        <p className="muted">За каждые 5 купленных кофе — 6-й бесплатно.</p>

        <div className={`free-banner ${profile.free_coffees > 0 ? "has-free" : ""}`}>
          <div>
            <div className="free-title">Бесплатные кофе</div>
            <div className="muted">
              {profile.free_coffees > 0
                ? "Покажи QR бармену, чтобы забрать"
                : "Накопи 5 штампов для подарка"}
            </div>
          </div>
          <div className="free-count">{profile.free_coffees}</div>
        </div>
      </section>

      <section className="card qr-box">
        <div className="eyebrow">Ваш код</div>
        <h2 className="card-title">Покажите QR бармену</h2>

        {error && <div className="alert alert-error" style={{ width: "100%" }}>{error}</div>}

        {token ? (
          <div className="qr-frame">
            <QRCodeSVG value={token} size={210} level="M" />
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
          {loadingQr ? "Обновляем..." : "Обновить QR"}
        </button>
      </section>
    </>
  );
}
