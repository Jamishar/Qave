import { useEffect } from "react";
import { NEW_YEAR_THEME, NewYearGiftIcon, NewYearHeroDecor } from "./NewYearDecor";
import type { UserProfile } from "../types";

function formatUzs(amount: number): string {
  return `${amount.toLocaleString("ru-RU")} сум`;
}

interface Props {
  profile: UserProfile;
  onRefreshProfile: () => Promise<void>;
  onOpenQr: () => void;
}

export function LoyaltyCard({ profile, onRefreshProfile, onOpenQr }: Props) {
  useEffect(() => {
    const onVisibilityChange = () => {
      if (document.visibilityState === "visible") {
        void onRefreshProfile();
      }
    };
    document.addEventListener("visibilitychange", onVisibilityChange);
    return () => document.removeEventListener("visibilitychange", onVisibilityChange);
  }, [onRefreshProfile]);

  const target = profile.stamps_target || 6;
  const spent = profile.current_cycle_spent_uzs;
  const sortedTiers = [...profile.tiers].sort((a, b) => a.min_spent_uzs - b.min_spent_uzs);
  const reachedTier = sortedTiers.filter((t) => spent >= t.min_spent_uzs).pop() || null;
  const nextTier = sortedTiers.find((t) => t.min_spent_uzs > spent) || null;

  let tierProgressPct = 100;
  if (nextTier) {
    const floor = reachedTier ? reachedTier.min_spent_uzs : 0;
    const span = Math.max(1, nextTier.min_spent_uzs - floor);
    tierProgressPct = Math.min(100, Math.max(0, ((spent - floor) / span) * 100));
  }

  const progressPct = Math.min(
    100,
    Math.round((Math.min(profile.stamps_count, target) / target) * 100)
  );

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
      </p>

      {sortedTiers.length > 0 && (
        <div className="tier-progress">
          <div className="tier-progress-head">
            {reachedTier ? (
              <>
                <span>
                  Уровень: <b>{reachedTier.title}{!nextTier ? " ★" : ""}</b>
                </span>
                <span className="tier-progress-spent">{formatUzs(spent)}</span>
              </>
            ) : (
              <>
                <span>
                  За квартал: <b>{formatUzs(spent)}</b>
                </span>
                {nextTier && (
                  <span className="tier-progress-goal">
                    Цель: <b>{nextTier.title}</b>
                  </span>
                )}
              </>
            )}
          </div>

          <div className="tier-progress-track" aria-hidden="true">
            <div className="tier-progress-fill" style={{ width: `${tierProgressPct}%` }} />
          </div>

          <div className="muted" style={{ fontSize: 12 }}>
            {nextTier
              ? `До уровня «${nextTier.title}» ещё ${formatUzs(nextTier.min_spent_uzs - spent)}`
              : "Максимальный уровень в этом квартале"}
          </div>
        </div>
      )}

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

      <button type="button" className="btn btn-primary hero-qr-btn" onClick={onOpenQr}>
        Показать QR на кассе
      </button>
    </section>

      <section className="card about-qave-card">
        <div className="about-qave-head">
          <div className="eyebrow">О компании</div>
          <h2 className="card-title about-qave-title">Qave — свежая обжарка кофе</h2>
        </div>

        <p className="about-qave-lead">
          Сами отбираем и обжариваем зерно под разные способы заваривания. В ассортименте —
          классические бленды, яркие моносорта арабики и робуста.
        </p>

        <p className="muted about-qave-sub">
          Здесь можно выбрать кофе на свой вкус и заказать свежее зерно для дома, офиса или кофейни.
        </p>

        <div className="about-qave-tags" aria-label="Направления Qave">
          <span className="about-qave-tag">Классические бленды</span>
          <span className="about-qave-tag">Моносорта арабики</span>
          <span className="about-qave-tag">Дом · Офис · Кофейня</span>
        </div>
      </section>
    </>
  );
}
