import { useCallback, useEffect, useState } from "react";
import WebApp from "@twa-dev/sdk";
import { api } from "./api/client";
import { AdminPanel } from "./components/AdminPanel";
import { BaristaScanner } from "./components/BaristaScanner";
import { LoyaltyCard } from "./components/LoyaltyCard";
import type { UserProfile } from "./types";

type MainView = "card" | "scanner" | "admin";

const ROLE_LABELS: Record<UserProfile["role"], string> = {
  client: "Клиент",
  barista: "Бармен",
  admin: "Админ",
};

export function App() {
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [view, setView] = useState<MainView>("card");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadProfile = useCallback(async (setDefaultView = false) => {
    try {
      const me = await api.getMe();
      setProfile(me);
      setError(null);
      if (setDefaultView) {
        if (me.role === "admin") setView("admin");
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
    try {
      WebApp.ready();
      WebApp.expand();
      WebApp.setHeaderColor("#f5f3ec");
      WebApp.setBackgroundColor("#f5f3ec");
    } catch {
      // ignore outside Telegram
    }
    void loadProfile(true);
  }, [loadProfile]);

  if (loading) {
    return (
      <main className="app-shell center-screen">
        <div className="splash-logo">QAVE</div>
        <div className="splash-tagline">от зерна до идеального эспрессо</div>
        <p className="muted">Загружаем карту лояльности...</p>
      </main>
    );
  }

  if (!profile) {
    return (
      <main className="app-shell center-screen">
        <div className="splash-logo">QAVE</div>
        <div className="alert alert-error">{error || "Не удалось авторизоваться"}</div>
        <button type="button" className="btn btn-primary" onClick={() => void loadProfile(true)}>
          Повторить
        </button>
      </main>
    );
  }

  const isBarista = profile.role === "barista" || profile.role === "admin";
  const isAdmin = profile.role === "admin";

  return (
    <main className="app-shell">
      <header className="app-header">
        <div className="brand">
          <h1 className="app-title">{profile.coffee_shop_name}</h1>
          <span className="brand-tagline">от зерна до идеального эспрессо</span>
        </div>
        <span className="role-badge">
          {profile.role === "barista" && profile.barista_name
            ? profile.barista_name
            : ROLE_LABELS[profile.role]}
        </span>
      </header>

      {(isBarista || isAdmin) && (
        <nav className="nav-tabs" aria-label="Основная навигация">
          {isAdmin && (
            <button
              type="button"
              className={`nav-tab ${view === "admin" ? "active" : ""}`}
              onClick={() => setView("admin")}
            >
              Админка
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

      {view === "card" && (
        <LoyaltyCard profile={profile} onRefreshProfile={() => loadProfile(false)} />
      )}
      {view === "scanner" && isBarista && <BaristaScanner />}
      {view === "admin" && isAdmin && <AdminPanel />}

      <footer className="app-footer">Свежеобжаренный кофе · каждый день</footer>
    </main>
  );
}
