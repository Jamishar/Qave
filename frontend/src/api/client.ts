import WebApp from "@twa-dev/sdk";
import type {
  ActionResult,
  AdminReport,
  AdminStats,
  AdminUsersPage,
  BaristaItem,
  ClientFilter,
  InviteCreateResponse,
  QRTokenResponse,
  ReportPeriod,
  ScannedClient,
  StaffRole,
  UserProfile,
} from "../types";

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

function getInitData(): string {
  try {
    return WebApp.initData || "";
  } catch {
    return "";
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const initData = getInitData();
  if (initData) {
    headers.set("X-Telegram-Init-Data", initData);
  }
  if (!(init.body instanceof FormData) && init.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(path, { ...init, headers });

  if (!res.ok) {
    let detail = `Ошибка сервера (${res.status})`;
    try {
      const data = await res.json();
      if (typeof data?.detail === "string") {
        detail = data.detail;
      }
    } catch {
      // ignore json parse error
    }
    throw new ApiError(detail, res.status);
  }

  if (res.status === 204) {
    return undefined as T;
  }

  return (await res.json()) as T;
}

function buildReportQuery(period: ReportPeriod, date?: string): string {
  const params = new URLSearchParams({ period });
  if (period === "day" && date) {
    params.set("date", date);
  }
  return params.toString();
}

export const api = {
  getMe: () => request<UserProfile>("/api/me"),
  createQr: () => request<QRTokenResponse>("/api/qr", { method: "POST" }),

  scanQr: (token: string) =>
    request<ScannedClient>("/api/barista/scan", {
      method: "POST",
      body: JSON.stringify({ token }),
    }),
  addStamp: (token: string) =>
    request<ActionResult>("/api/barista/stamp", {
      method: "POST",
      body: JSON.stringify({ token }),
    }),
  redeemCoffee: (token: string) =>
    request<ActionResult>("/api/barista/redeem", {
      method: "POST",
      body: JSON.stringify({ token }),
    }),

  getStats: () => request<AdminStats>("/api/admin/stats"),
  getReport: (period: ReportPeriod, date?: string) =>
    request<AdminReport>(`/api/admin/report?${buildReportQuery(period, date)}`),
  exportReport: (period: ReportPeriod, date?: string) =>
    request<{ status: string; message: string }>(
      `/api/admin/report/export?${buildReportQuery(period, date)}`,
      { method: "POST" }
    ),

  getUsers: (
    limit = 50,
    offset = 0,
    search = "",
    filter: ClientFilter = "all"
  ) => {
    const params = new URLSearchParams({
      limit: String(limit),
      offset: String(offset),
      filter,
    });
    if (search.trim()) {
      params.set("search", search.trim());
    }
    return request<AdminUsersPage>(`/api/admin/users?${params.toString()}`);
  },
  exportUsers: () =>
    request<{ status: string; message: string }>("/api/admin/users/export", {
      method: "POST",
    }),

  getBaristas: () => request<BaristaItem[]>("/api/admin/baristas"),
  createInvite: (barista_name: string, role: StaffRole = "barista") =>
    request<InviteCreateResponse>("/api/admin/invite", {
      method: "POST",
      body: JSON.stringify({ barista_name, role }),
    }),
  demoteBarista: (userId: number) =>
    request<void>(`/api/admin/baristas/${userId}`, { method: "DELETE" }),

  sendBroadcast: (text: string, image: File | null) => {
    const formData = new FormData();
    formData.append("text", text);
    if (image) {
      formData.append("image", image);
    }
    return request<{ status: string; message: string }>("/api/admin/broadcast", {
      method: "POST",
      body: formData,
    });
  },
};
