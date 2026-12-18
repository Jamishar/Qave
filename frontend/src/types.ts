export type UserRole = "client" | "barista" | "manager" | "director" | "admin";
export type StaffRole = "barista" | "manager" | "director" | "admin";
export type ReportPeriod = "day" | "month" | "quarter" | "year" | "all";
export type ClientFilter = "all" | "free" | "inactive" | "blocked";
export type ShiftAction = "stamp" | "redeem" | "adjust_plus" | "adjust_minus";
export type ClientTab = "home" | "qr" | "history" | "profile";

export interface RewardTier {
  tier: number;
  min_spent_uzs: number;
  title: string;
  drinks_description: string;
}

export interface CouponItem {
  id: number;
  tier: number;
  title: string;
  drinks_description: string;
  created_at: string;
}

export interface UserProfile {
  id: number;
  telegram_id: number;
  first_name: string | null;
  last_name: string | null;
  username: string | null;
  created_at: string | null;
  role: UserRole;
  barista_name: string | null;
  stamps_count: number;
  stamps_target: number;
  current_cycle_spent_uzs: number;
  free_coffees: number;
  coupons: CouponItem[];
  tiers: RewardTier[];
  is_shift_open: boolean;
  coffee_shop_name: string;
}

export interface ClientHistoryItem {
  id: number;
  action: ShiftAction;
  amount_uzs: number;
  created_at: string;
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
  stamps_target: number;
  current_cycle_spent_uzs: number;
  free_coffees: number;
  coupons: CouponItem[];
}

export interface ActionResult {
  status: string;
  action: "stamp" | "redeem";
  client_id: number;
  stamps_count: number;
  stamps_added?: number;
  current_cycle_spent_uzs: number;
  free_coffees: number;
  earned_free_coffee: boolean;
  earned_tier: RewardTier | null;
}

export interface AdminStats {
  today_clients: number;
  today_stamps: number;
  today_redeems: number;
  today_adjust_plus: number;
  today_adjust_minus: number;
}

export interface DailyReportRow {
  date: string;
  unique_clients: number;
  stamps: number;
  redeems: number;
  adjust_plus: number;
  adjust_minus: number;
}

export interface AdminReport {
  period: ReportPeriod;
  label: string;
  unique_clients: number;
  new_users: number;
  stamps: number;
  redeems: number;
  adjust_plus: number;
  adjust_minus: number;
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
  current_cycle_spent_uzs: number;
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
  author_name: string;
  source_slot: string | null;
  text: string;
  has_image: boolean;
  delivered_count: number;
  blocked_count: number;
  clicks_count: number;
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

export interface AutoBroadcastSlot {
  slot_time: string;
  text: string;
  has_image: boolean;
  is_enabled: boolean;
  updated_by_name: string | null;
  updated_at: string | null;
}

export interface ShiftTransactionItem {
  id: number;
  action: ShiftAction;
  client_id: number;
  client_label: string;
  barista_id: number;
  barista_name: string;
  amount_uzs: number;
  created_at: string;
}

export interface ShiftSummary {
  is_shift_open: boolean;
  shift_updated_by_name: string | null;
  shift_updated_at: string | null;
  today_stamps: number;
  today_redeems: number;
  today_adjust_plus: number;
  today_adjust_minus: number;
  transactions: ShiftTransactionItem[];
}

export interface AdjustStampsResult {
  client_id: number;
  client_label: string;
  stamps_count: number;
  free_coffees: number;
  stamps_delta?: number;
}

export interface ShiftClientDetail {
  id: number;
  telegram_id: number;
  first_name: string | null;
  last_name: string | null;
  username: string | null;
  role: UserRole;
  barista_name: string | null;
  stamps_count: number;
  stamps_target: number;
  current_cycle_spent_uzs: number;
  free_coffees: number;
  coupons: CouponItem[];
  total_stamps: number;
  last_visit_at: string | null;
  created_at: string | null;
  is_blocked: boolean;
}
