export type UserRole = "client" | "barista" | "admin";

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

export interface AdminUserItem {
  id: number;
  telegram_id: number;
  role: UserRole;
  barista_name: string | null;
  stamps_count: number;
  free_coffees: number;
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
  barista_name: string | null;
}

export interface InviteCreateResponse {
  token: string;
  barista_name: string;
  invite_url: string;
  expires_at: string;
}
