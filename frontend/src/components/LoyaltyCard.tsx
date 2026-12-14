import { useCallback, useEffect, useState } from "react";
import { QRCodeSVG } from "qrcode.react";
import { api } from "../api/client";
import {
  NEW_YEAR_THEME,
  NewYearGiftIcon,
  NewYearHeroDecor,
  NewYearQrDecor,
} from "./NewYearDecor";
import type { UserProfile } from "../types";

const REFRESH_INTERVAL_SEC = 60;

function formatUzs(amount: number): string {
  return `${amount.toLocaleString("ru-RU")} сум`;
}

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

  const target = profile.stamps_target || 6;
  const sortedTiers = [...profile.tiers].sort((a, b) => a.min_spent_uzs - b.min_spent_uzs);
  const currentTier =
    sortedTiers.filter((t) => profile.current_cycle_spent_uzs >= t.min_spent_uzs).pop() ||
    sortedTiers[0];
  const nextTier = sortedTiers.find((t) => t.min_spent_uzs > profile.current_cycle_spent_uzs);

  const progressPct = Math.min(100, Math.round((Math.min(profile.stamps_count, target) / target) * 100));

  return (
    <>
      <section className="card loyalty-hero">
        <NewYearHeroDecor />

        <div className="hero-head">
          <div>
            <div className="eyebrow">
              {NEW_YEAR_THEME ? "Новогодняя карта" : "Карта гостя"}
            </div>
            <h2 className="card-title">Ваши штампы</h2>
          </div>
          <div className="hero-counter">
            {profile.stamps_count}
            <small>/{target}</small>
          </div>
        </div>

        <div className="progress-track">
          <div className="progress-fill" style={{ width: `${progressPct}%` }} />
        </div>

        <div
          className="stamps-grid stamps-grid-6"
          aria-label={`Собрано ${profile.stamps_count} из ${target} штампов`}
        >
          {Array.from({ length: target }, (_, index) => {
            const filled = index < profile.stamps_count;
            return (
              <div
                key={index}
                data-i={index + 1}
                className={`stamp-slot ${filled ? "filled" : ""}`}
              >
                {filled ? (NEW_YEAR_THEME ? "✦" : "☕") : index + 1}
              </div>
            );
          })}
        </div>

        <p className="muted">
          За каждые {target} купленных кофе — {target + 1}-й в подарок.
          {currentTier && (
            <>
              {" "}
              Накоплено за квартал: <b>{formatUzs(profile.current_cycle_spent_uzs)}</b> (уровень:{" "}
              <b>{currentTier.title}</b>
              {nextTier
                ? `, до «${nextTier.title}» ещё ${formatUzs(nextTier.min_spent_uzs - profile.current_cycle_spent_uzs)}`
                : ""}
              ).
            </>
          )}
        </p>

        <div className={`free-banner ${profile.coupons.length > 0 ? "has-free" : ""}`}>
          <div className="free-left">
            <NewYearGiftIcon />
            <div>
              <div className="free-title">
                {NEW_YEAR_THEME ? "Подарочные кофе" : "Подарочные купоны"}
              </div>
              <div className="muted">
                {profile.coupons.length > 0
                  ? "Покажите QR бариста, чтобы забрать напиток"
                  : `Накопите ${target} штампов для подарка`}
              </div>
            </div>
          </div>
          <div className="free-count">{profile.coupons.length}</div>
        </div>

        {profile.coupons.length > 0 && (
          <div className="list">
            {profile.coupons.map((coupon) => (
              <div key={coupon.id} className="coupon-card">
                <div style={{ fontWeight: 700, fontSize: 14 }}>
                  🎁 Уровень {coupon.tier} · {coupon.title}
                </div>
                <div className="muted">{coupon.drinks_description}</div>
              </div>
            ))}
          </div>
        )}
      </section>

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
