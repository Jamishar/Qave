import { useCallback, useEffect, useState } from "react";
import WebApp from "@twa-dev/sdk";
import logoDefault from "./assets/qave-logo.png";
import logoSanta from "./assets/qave-logo-santa.png";
import { api } from "./api/client";
import { AdminPanel } from "./components/AdminPanel";
import { BaristaScanner } from "./components/BaristaScanner";
import { BottomNav } from "./components/BottomNav";
import { HistoryScreen } from "./components/HistoryScreen";
import { LoyaltyCard } from "./components/LoyaltyCard";
import {
  NEW_YEAR_THEME,
  NewYearGarland,
  NewYearSnow,
  NewYearSnowCap,
} from "./components/NewYearDecor";
import { ProfileScreen } from "./components/ProfileScreen";
import { QrScreen } from "./components/QrScreen";
import type { ClientTab, UserProfile } from "./types";

type MainView = "card" | "scanner" | "admin";

const ROLE_LABELS: Record<UserProfile["role"], string> = {
  client: "Клиент",
  barista: "Бармен",
  manager: "Менеджер",
  director: "Директор",
  admin: "Админ",
};

export function App() {
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [view, setView] = useState<MainView>("card");
  const [clientTab, setClientTab] = useState<ClientTab>("home");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadProfile = useCallback(async (setDefaultView = false) => {
    try {
      const me = await api.getMe();
      setProfile(me);
      setError(null);
      if (setDefaultView) {
        if (me.role === "admin" || me.role === "director" || me.role === "manager") setView("admin");
        else if (me.role === "barista") setView("scanner");
        else setView("card");
      }
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Откройте приложение через Telegram-бота"
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    document.body.classList.toggle("theme-ny", NEW_YEAR_THEME);
    return () => {
      document.body.classList.remove("theme-ny");
    };
  }, []);

  useEffect(() => {
    try {
      WebApp.ready();
      WebApp.expand();
      WebApp.setHeaderColor("#c8cda0");
      WebApp.setBackgroundColor("#c8cda0");
    } catch {
      // ignore outside Telegram
    }
    void loadProfile(true);
    const params = new URLSearchParams(window.location.search);
    const bRaw = params.get("b");
    if (bRaw && /^\d+$/.test(bRaw)) {
      void api.trackBroadcastClick(Number(bRaw)).catch(() => {});
    }
  }, [loadProfile]);

  const brandLogoSrc = NEW_YEAR_THEME ? logoSanta : logoDefault;

  if (loading) {
    return (
      <main className="app-shell center-screen">
        <div className="splash-brand">
          <img className="splash-logo-img" src={brandLogoSrc} alt="Qave" />
          <div className="splash-logo">Qave</div>
        </div>
        <div className="splash-tagline">от зёрен до идеального эспрессо</div>
        <p className="muted">Загружаем карту лояльности...</p>
      </main>
    );
  }

  if (!profile) {
    return (
      <main className="app-shell center-screen">
        <div className="splash-brand">
          <img className="splash-logo-img" src={brandLogoSrc} alt="Qave" />
          <div className="splash-logo">Qave</div>
        </div>
        <div className="alert alert-error">{error || "Не удалось авторизоваться"}</div>
        <button type="button" className="btn btn-primary" onClick={() => void loadProfile(true)}>
          Повторить
        </button>
      </main>
    );
  }

  const isBarista =
    profile.role === "barista" ||
    profile.role === "manager" ||
    profile.role === "director" ||
    profile.role === "admin";
  const isAdminOrManager =
    profile.role === "admin" || profile.role === "director" || profile.role === "manager";

  const handleClientTabChange = (tab: ClientTab) => {
    setClientTab(tab);
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  return (
    <>
      <NewYearSnow />
      <main className={`app-shell ${view === "card" ? "has-bottom-nav" : ""}`}>
        <div className="header-wrap">
          <header className="app-header">
            <NewYearSnowCap />
            <div className="brand">
              <div className="brand-main">
                <img className="brand-logo" src={brandLogoSrc} alt={profile.coffee_shop_name} />
                <h1 className="app-title">{profile.coffee_shop_name}</h1>
              </div>
              <span className="brand-tagline">от зёрен до идеального эспрессо</span>
            </div>
            <span className="role-badge">
              {(profile.role === "barista" ||
                profile.role === "manager" ||
                profile.role === "director") &&
              profile.barista_name
                ? profile.barista_name
                : ROLE_LABELS[profile.role]}
            </span>
          </header>
          <NewYearGarland />
        </div>

      {(isBarista || isAdminOrManager) && (
        <nav className="nav-tabs" aria-label="Основная навигация">
          {isAdminOrManager && (
            <button
              type="button"
              className={`nav-tab ${view === "admin" ? "active" : ""}`}
              onClick={() => setView("admin")}
            >
              {profile.role === "manager" ? "Смена" : "Админка"}
            </button>
          )}
          {isBarista && (
            <button
              type="button"
              className={`nav-tab ${view === "scanner" ? "active" : ""}`}
              onClick={() => setView("scanner")}
            >
              Сканер
            </button>
          )}
          <button
            type="button"
            className={`nav-tab ${view === "card" ? "active" : ""}`}
            onClick={() => setView("card")}
          >
            Моя карта
          </button>
        </nav>
      )}

      {view === "card" && clientTab === "home" && (
        <LoyaltyCard
          profile={profile}
          onRefreshProfile={() => loadProfile(false)}
          onOpenQr={() => handleClientTabChange("qr")}
        />
      )}
      {view === "card" && clientTab === "qr" && (
        <QrScreen profile={profile} onRefreshProfile={() => loadProfile(false)} />
      )}
      {view === "card" && clientTab === "history" && <HistoryScreen />}
      {view === "card" && clientTab === "profile" && <ProfileScreen profile={profile} />}
      {view === "scanner" && isBarista && (
        <BaristaScanner
          isShiftOpen={profile.is_shift_open}
          onRefreshShift={() => loadProfile(false)}
        />
      )}
      {view === "admin" && isAdminOrManager && (
        <AdminPanel
          role={
            profile.role === "admin"
              ? "admin"
              : profile.role === "director"
                ? "director"
                : "manager"
          }
          onShiftChanged={() => loadProfile(false)}
        />
      )}

      <footer className="app-footer">
        {NEW_YEAR_THEME
          ? "С Новым годом · свежеобжаренный кофе каждый день"
          : "Свежеобжаренный кофе · каждый день"}
      </footer>
    </main>
    {view === "card" && <BottomNav activeTab={clientTab} onChange={handleClientTabChange} />}
    </>
  );
}
