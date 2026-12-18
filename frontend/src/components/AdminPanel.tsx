import { useState } from "react";
import { AdminBroadcast } from "./AdminBroadcast";
import { AdminDatabase } from "./AdminDatabase";
import { AdminShift } from "./AdminShift";
import { AdminStaff } from "./AdminStaff";
import { AdminStats } from "./AdminStats";
import { AdminTiers } from "./AdminTiers";

type AdminTab = "stats" | "shift" | "staff" | "broadcast";
type StatsSubView = "summary" | "database" | "tiers";

interface Props {
  role: "admin" | "director" | "manager";
  onShiftChanged?: () => Promise<void>;
}

export function AdminPanel({ role, onShiftChanged }: Props) {
  const hasFullAdmin = role === "admin" || role === "director";
  const [tab, setTab] = useState<AdminTab>(hasFullAdmin ? "stats" : "shift");
  const [statsView, setStatsView] = useState<StatsSubView>("summary");

  const selectTab = (next: AdminTab) => {
    setTab(next);
    setStatsView("summary");
  };

  return (
    <>
      <nav className="nav-tabs" aria-label="Разделы управления">
        {hasFullAdmin && (
          <button
            type="button"
            className={`nav-tab ${tab === "stats" ? "active" : ""}`}
            onClick={() => selectTab("stats")}
          >
            Статистика
          </button>
        )}
        <button
          type="button"
          className={`nav-tab ${tab === "shift" ? "active" : ""}`}
          onClick={() => selectTab("shift")}
        >
          Смена
        </button>
        <button
          type="button"
          className={`nav-tab ${tab === "staff" ? "active" : ""}`}
          onClick={() => selectTab("staff")}
        >
          Персонал
        </button>
        <button
          type="button"
          className={`nav-tab ${tab === "broadcast" ? "active" : ""}`}
          onClick={() => selectTab("broadcast")}
        >
          Рассылка
        </button>
      </nav>

      {hasFullAdmin &&
        tab === "stats" &&
        (statsView === "database" ? (
          <AdminDatabase onBack={() => setStatsView("summary")} />
        ) : statsView === "tiers" ? (
          <AdminTiers onBack={() => setStatsView("summary")} />
        ) : (
          <AdminStats
            onOpenDatabase={() => setStatsView("database")}
            onOpenTiers={() => setStatsView("tiers")}
          />
        ))}
      {tab === "shift" && <AdminShift onShiftChanged={onShiftChanged} />}
      {tab === "staff" && <AdminStaff currentRole={role} />}
      {tab === "broadcast" && <AdminBroadcast currentRole={role} />}
    </>
  );
}
