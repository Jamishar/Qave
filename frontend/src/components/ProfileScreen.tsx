import { NEW_YEAR_THEME, NewYearCardCorner, NewYearHeroDecor } from "./NewYearDecor";
import type { UserProfile } from "../types";

function formatUzs(amount: number): string {
  return `${amount.toLocaleString("ru-RU")} сум`;
}

function formatDate(iso: string | null): string {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleDateString("ru-RU", {
      timeZone: "Asia/Tashkent",
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
    });
  } catch {
    return "—";
  }
}

interface Props {
  profile: UserProfile;
}

export function ProfileScreen({ profile }: Props) {
  const fullName =
    [profile.first_name, profile.last_name].filter(Boolean).join(" ").trim() ||
    profile.barista_name ||
    `Гость #${profile.id}`;

  const initials = fullName
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() || "")
    .join("");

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

  return (
    <>
      <section className="card profile-card">
        <NewYearCardCorner />
        <div className="eyebrow">Личный кабинет</div>

        <div className="profile-head">
          <div className="profile-avatar" aria-hidden="true">
            {initials || "Q"}
          </div>
          <div className="profile-identity">
            <div className="profile-name">{fullName}</div>
            <div className="muted">
              {profile.username ? `@${profile.username}` : "Гость кофейни"}
            </div>
          </div>
        </div>

        <div className="profile-meta-grid">
          <div className="profile-meta-tile">
            <span className="profile-meta-label">Telegram ID</span>
            <span className="profile-meta-val">{profile.telegram_id}</span>
          </div>
          <div className="profile-meta-tile">
            <span className="profile-meta-label">С нами с</span>
            <span className="profile-meta-val">{formatDate(profile.created_at)}</span>
          </div>
        </div>
      </section>

      {sortedTiers.length > 0 && (
        <>
          <section className="card loyalty-hero tier-hero-card">
            <NewYearHeroDecor />

            <div className="tier-hero-top">
              <div>
                <div className="eyebrow">
                  {NEW_YEAR_THEME ? "Зимний квартал" : "Квартальный статус"}
                </div>
                <h2 className="card-title">
                  {reachedTier
                    ? `${reachedTier.title}`
                    : sortedTiers[0].title}
                </h2>
              </div>
              <span className="tier-badge-pill">
                {reachedTier
                  ? `Ур. ${reachedTier.tier}${!nextTier ? " ✦" : ""}`
                  : `Цель · Ур. ${sortedTiers[0].tier}`}
              </span>
            </div>

            <div className="tier-hero-spent-block">
              <div className="muted">Потрачено за квартал</div>
              <div className="tier-hero-spent">{formatUzs(spent)}</div>
            </div>

            <div className="tier-hero-track" aria-hidden="true">
              <div className="tier-hero-fill" style={{ width: `${tierProgressPct}%` }} />
            </div>

            <div className="tier-hero-foot">
              <div className="muted">
                {nextTier
                  ? `До уровня «${nextTier.title}» ещё ${formatUzs(nextTier.min_spent_uzs - spent)}`
                  : `Максимальный уровень «${reachedTier?.title || "Премиум"}» достигнут`}
              </div>
              {reachedTier && (
                <div className="tier-hero-drinks">
                  <span>В подарок:</span> {reachedTier.drinks_description}
                </div>
              )}
            </div>
          </section>

          <section className="card">
            <div className="profile-section-head">
              <div>
                <div className="eyebrow">Программа лояльности</div>
                <h2 className="card-title">Все уровни</h2>
              </div>
              <span className="tier-reset-pill">Сброс раз в квартал</span>
            </div>

            <div className="tiers-roadmap">
              {sortedTiers.map((tier) => {
                const isActive = reachedTier !== null && reachedTier.tier === tier.tier;
                const isPassed =
                  reachedTier !== null && tier.min_spent_uzs < reachedTier.min_spent_uzs;
                return (
                  <div
                    key={tier.tier}
                    className={`tier-step ${isActive ? "active" : isPassed ? "passed" : ""}`}
                  >
                    <div className="tier-step-num" aria-hidden="true">
                      {isPassed ? "✓" : `0${tier.tier}`}
                    </div>
                    <div className="tier-step-body">
                      <div className="tier-step-head">
                        <span className="tier-step-title">
                          {tier.title}
                          {isActive && <span className="tier-step-tag">Текущий</span>}
                        </span>
                        <span className="tier-step-threshold">
                          от {formatUzs(tier.min_spent_uzs)}
                        </span>
                      </div>
                      <div className="muted">{tier.drinks_description}</div>
                    </div>
                  </div>
                );
              })}
            </div>
          </section>
        </>
      )}
    </>
  );
}
