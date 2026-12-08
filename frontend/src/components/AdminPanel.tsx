import { useState } from "react";
import { AdminBroadcast } from "./AdminBroadcast";
import { AdminDatabase } from "./AdminDatabase";
import { AdminShift } from "./AdminShift";
import { AdminStaff } from "./AdminStaff";
import { AdminStats } from "./AdminStats";

type AdminTab = "stats" | "shift" | "staff" | "broadcast";

interface Props {
  role: "admin" | "manager";
}

export function AdminPanel({ role }: Props) {
  const isAdmin = role === "admin";
  const [tab, setTab] = useState<AdminTab>(isAdmin ? "stats" : "shift");
  const [showDatabase, setShowDatabase] = useState(false);

  const selectTab = (next: AdminTab) => {
    setTab(next);
    setShowDatabase(false);
  };

  return (
    <>
      <nav className="nav-tabs" aria-label="Разделы управления">
        {isAdmin && (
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
        {isAdmin && (
          <button
            type="button"
            className={`nav-tab ${tab === "broadcast" ? "active" : ""}`}
            onClick={() => selectTab("broadcast")}
          >
            Рассылка
          </button>
        )}
      </nav>

      {isAdmin &&
        tab === "stats" &&
        (showDatabase ? (
          <AdminDatabase onBack={() => setShowDatabase(false)} />
        ) : (
          <AdminStats onOpenDatabase={() => setShowDatabase(true)} />
        ))}
      {tab === "shift" && <AdminShift />}
      {tab === "staff" && <AdminStaff currentRole={role} />}
      {isAdmin && tab === "broadcast" && <AdminBroadcast />}
    </>
  );
}
