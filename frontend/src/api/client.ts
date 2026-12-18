import WebApp from "@twa-dev/sdk";
import type {
  ActionResult,
  AdjustStampsResult,
  AdminReport,
  AdminStats,
  AdminUsersPage,
  AutoBroadcastSlot,
  BaristaItem,
  BroadcastItem,
  BroadcastsPage,
  ClientFilter,
  ClientHistoryItem,
  InviteCreateResponse,
  QRTokenResponse,
  ReportPeriod,
  RewardTier,
  ScannedClient,
  ShiftClientDetail,
  ShiftSummary,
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

export interface ReportQueryParams {
  period: ReportPeriod;
  date?: string;
  year?: number;
  month?: number;
  quarter?: number;
}

function buildReportQuery(q: ReportQueryParams): string {
  const params = new URLSearchParams({ period: q.period });
  if (q.period === "day" && q.date) {
    params.set("date", q.date);
  }
  if (q.period === "month") {
    if (q.year) params.set("year", String(q.year));
    if (q.month) params.set("month", String(q.month));
  }
  if (q.period === "quarter") {
    if (q.year) params.set("year", String(q.year));
    if (q.quarter) params.set("quarter", String(q.quarter));
  }
  if (q.period === "year" && q.year) {
    params.set("year", String(q.year));
  }
  return params.toString();
}

export const api = {
  getMe: () => request<UserProfile>("/api/me"),
  getHistory: () => request<ClientHistoryItem[]>("/api/history"),
  createQr: () => request<QRTokenResponse>("/api/qr", { method: "POST" }),
  trackBroadcastClick: (broadcast_id: number) =>
    request<{ ok: boolean }>("/api/broadcast-click", {
      method: "POST",
      body: JSON.stringify({ broadcast_id }),
    }),

  scanQr: (token: string) =>
    request<ScannedClient>("/api/barista/scan", {
      method: "POST",
      body: JSON.stringify({ token }),
    }),
  addStamp: (token: string, amount_uzs: number, count = 1) =>
    request<ActionResult>("/api/barista/stamp", {
      method: "POST",
      body: JSON.stringify({ token, amount_uzs, count }),
    }),
  redeemCoffee: (token: string, coupon_id: number) =>
    request<ActionResult>("/api/barista/redeem", {
      method: "POST",
      body: JSON.stringify({ token, coupon_id }),
    }),

  getStats: () => request<AdminStats>("/api/admin/stats"),
  getReport: (q: ReportQueryParams) =>
    request<AdminReport>(`/api/admin/report?${buildReportQuery(q)}`),
  exportReport: (q: ReportQueryParams) =>
    request<{ status: string; message: string }>(
      `/api/admin/report/export?${buildReportQuery(q)}`,
      { method: "POST" }
    ),

  getTiers: () => request<RewardTier[]>("/api/admin/tiers"),
  updateTier: (tier: number, payload: { min_spent_uzs: number; title: string; drinks_description: string }) =>
    request<RewardTier>(`/api/admin/tiers/${tier}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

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
  renameBarista: (userId: number, barista_name: string) =>
    request<BaristaItem>(`/api/admin/baristas/${userId}`, {
      method: "PATCH",
      body: JSON.stringify({ barista_name }),
    }),
  demoteBarista: (userId: number) =>
    request<void>(`/api/admin/baristas/${userId}`, { method: "DELETE" }),

  getShift: () => request<ShiftSummary>("/api/admin/shift"),
  setShiftStatus: (is_open: boolean) =>
    request<ShiftSummary>("/api/admin/shift/status", {
      method: "PUT",
      body: JSON.stringify({ is_open }),
    }),
  getShiftClient: (clientId: number) =>
    request<ShiftClientDetail>(`/api/admin/shift/client/${clientId}`),
  adjustStamps: (query: string, delta: 1 | -1, count = 1, amount_uzs = 0) =>
    request<AdjustStampsResult>("/api/admin/shift/adjust", {
      method: "POST",
      body: JSON.stringify({ query, delta, count, amount_uzs }),
    }),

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
  getBroadcasts: (limit = 7, offset = 0, dateFrom = "", dateTo = "") => {
    const params = new URLSearchParams({
      limit: String(limit),
      offset: String(offset),
    });
    if (dateFrom) params.set("date_from", dateFrom);
    if (dateTo) params.set("date_to", dateTo);
    return request<BroadcastsPage>(`/api/admin/broadcasts?${params.toString()}`);
  },
  editBroadcast: (id: number, text: string) =>
    request<BroadcastItem>(`/api/admin/broadcasts/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ text }),
    }),
  deleteBroadcast: (id: number) =>
    request<{ status: string; message: string }>(`/api/admin/broadcasts/${id}`, {
      method: "DELETE",
    }),

  getBroadcastSlots: () => request<AutoBroadcastSlot[]>("/api/admin/broadcasts/slots"),
  updateBroadcastSlot: (
    slotTime: string,
    payload: { text: string; isEnabled: boolean; clearImage?: boolean; image?: File | null }
  ) => {
    const formData = new FormData();
    formData.append("text", payload.text);
    formData.append("is_enabled", String(payload.isEnabled));
    formData.append("clear_image", String(Boolean(payload.clearImage)));
    if (payload.image) {
      formData.append("image", payload.image);
    }
    return request<AutoBroadcastSlot>(`/api/admin/broadcasts/slots/${encodeURIComponent(slotTime)}`, {
      method: "PUT",
      body: formData,
    });
  },
};
