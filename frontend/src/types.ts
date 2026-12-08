export type UserRole = "client" | "barista" | "manager" | "admin";
export type StaffRole = "barista" | "manager" | "admin";
export type ReportPeriod = "day" | "month" | "quarter" | "year" | "all";
export type ClientFilter = "all" | "free" | "inactive" | "blocked";

export interface UserProfile {
  id: number;
  telegram_id: number;
  role: UserRole;
  barista_name: string | null;
  stamps_count: number;
  free_coffees: number;
  coffee_shop_name: string;
}

export interface QRTokenResponse {
  token: string;
  expires_at: string;
  ttl_seconds: number;
}

export interface ScannedClient {
  client_id: number;
  telegram_id: number;
  stamps_count: number;
  free_coffees: number;
}

export interface ActionResult {
  status: string;
  action: "stamp" | "redeem";
  client_id: number;
  stamps_count: number;
  free_coffees: number;
  earned_free_coffee: boolean;
}

export interface AdminStats {
  today_clients: number;
  today_stamps: number;
  today_redeems: number;
}

export interface DailyReportRow {
  date: string;
  unique_clients: number;
  stamps: number;
  redeems: number;
}

export interface AdminReport {
  period: ReportPeriod;
  label: string;
  unique_clients: number;
  new_users: number;
  stamps: number;
  redeems: number;
  daily: DailyReportRow[];
}

export interface AdminUserItem {
  id: number;
  telegram_id: number;
  first_name: string | null;
  last_name: string | null;
  username: string | null;
  role: UserRole;
  barista_name: string | null;
  stamps_count: number;
  free_coffees: number;
  total_stamps: number;
  last_visit_at: string | null;
  created_at: string | null;
  is_blocked: boolean;
}

export interface AdminUsersPage {
  total: number;
  limit: number;
  offset: number;
  items: AdminUserItem[];
}

export interface BaristaItem {
  id: number;
  telegram_id: number;
  role: StaffRole;
  barista_name: string | null;
  is_protected: boolean;
}

export interface InviteCreateResponse {
  token: string;
  role: StaffRole;
  barista_name: string;
  invite_url: string;
  expires_at: string;
}

export interface BroadcastItem {
  id: number;
  text: string;
  has_image: boolean;
  delivered_count: number;
  blocked_count: number;
  status: string;
  created_at: string;
  updated_at: string | null;
}

export interface BroadcastsPage {
  total: number;
  limit: number;
  offset: number;
  items: BroadcastItem[];
}

export type ShiftAction = "stamp" | "redeem" | "adjust_plus" | "adjust_minus";

export interface ShiftTransactionItem {
  id: number;
  action: ShiftAction;
  client_id: number;
  client_label: string;
  barista_id: number;
  barista_name: string;
  created_at: string;
}

export interface ShiftSummary {
  today_stamps: number;
  today_redeems: number;
  transactions: ShiftTransactionItem[];
}

export interface AdjustStampsResponse {
  client_id: number;
  client_label: string;
  stamps_count: number;
  free_coffees: number;
}
