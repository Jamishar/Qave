import { useState } from "react";
import { AdminBroadcast } from "./AdminBroadcast";
import { AdminDatabase } from "./AdminDatabase";
import { AdminStaff } from "./AdminStaff";
import { AdminStats } from "./AdminStats";

type AdminTab = "stats" | "staff" | "broadcast";

export function AdminPanel() {
  const [tab, setTab] = useState<AdminTab>("stats");
  const [showDatabase, setShowDatabase] = useState(false);

  const selectTab = (next: AdminTab) => {
    setTab(next);
    setShowDatabase(false);
  };

  return (
    <>
      <nav className="nav-tabs" aria-label="Разделы админки">
        <button
          type="button"
          className={`nav-tab ${tab === "stats" ? "active" : ""}`}
          onClick={() => selectTab("stats")}
        >
          Статистика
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

      {tab === "stats" &&
        (showDatabase ? (
          <AdminDatabase onBack={() => setShowDatabase(false)} />
        ) : (
          <AdminStats onOpenDatabase={() => setShowDatabase(true)} />
        ))}
      {tab === "staff" && <AdminStaff />}
      {tab === "broadcast" && <AdminBroadcast />}
    </>
  );
}
