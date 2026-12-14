export type AccountStatus = "PENDING_EMAIL_VERIFICATION" | "ACTIVE" | "SUSPENDED" | "DEACTIVATED" | "UNDER_REVIEW";
export type VerificationState = "NOT_STARTED" | "PENDING" | "UNDER_REVIEW" | "VERIFIED" | "REJECTED" | "EXPIRED";

export interface Profile { country: string; phone: string; phone_verified: boolean; preferred_language: string; photo_url: string | null }
export interface OrgSummary {
  id: string; name: string; role: string; role_name: string; permissions: string[]; verification_status: VerificationState;
}
export interface Me {
  id: string; email: string; username: string; first_name: string; last_name: string;
  account_type: "INDIVIDUAL" | "BUSINESS"; status: AccountStatus; email_verified: boolean;
  identity_verification: VerificationState; profile: Profile | null; roles: string[]; permissions: string[];
  organizations: OrgSummary[]; unread_notifications: number; date_joined: string;
}
export interface AuthPayload { access: string; expires_in: number; user: Me }
export interface Option { code: string; name: string }
export interface MetaOptions {
  countries: Option[]; languages: Option[]; organization_types: { value: string; label: string }[];
  legal_versions: Record<string, string>; otp: { length: number; ttl_minutes: number; resend_cooldown_seconds: number };
}
export interface Session { id: string; device: string; ip: string | null; created_at: string; last_used_at: string; current: boolean }
export interface AppNotification { id: string; kind: string; title: string; body: string; read: boolean; created_at: string }
export interface Member { id: string; username: string; name: string; role: string; role_name: string; job_title: string; status: string }
export interface Organization {
  id: string; legal_name: string; trading_name: string; org_type: string; country: string; registration_number: string;
  email: string; phone: string; address: string; website: string; verification_status: VerificationState;
  my_role?: string; my_permissions?: string[];
}
export interface VerificationOverview {
  email: { status: string; address: string; verified_at: string | null };
  phone: { status: string; provided: boolean; note: string };
  identity: { status: VerificationState; reason: string };
  organizations: { id: string; name: string; status: VerificationState }[];
  product: { available: boolean; note: string };
}

export interface Statuses { identity: string; authenticity: string; ownership: string; security: string; security_message?: string }
export interface ProductSummary { id: string; hakio_id: string; category: string; brand: string; model: string; attributes: Record<string, string | number>; condition: string; statuses: Statuses; ownership_label?: string }
export interface Evidence { id: string; kind: string; content_type: string; note: string; status: string; review_note: string; created_at: string }
export interface ProductDetail extends ProductSummary {
  identifiers: { kind: string; value: string }[];
  ownership: { label: string; status: string; basis: string; since: string; is_organization: boolean; organization_id: string | null } | null;
  can_manage: boolean; evidence: Evidence[]; pending_transfer: boolean; security_history: { from: string; to: string; reason: string; at: string }[];
}
export interface TimelineEvent { id?: string; kind: string; summary: string; occurred_at: string; source: string; organization: string; visibility?: string }
export interface Passport {
  hakio_id: string; category: string; brand: string; model: string; attributes: Record<string, string | number>; registered_on: string;
  identifiers: { kind: string; masked: string }[]; statuses: Statuses; ownership_changes: number; timeline: TimelineEvent[]; notes: string[];
}
export interface Listing {
  id: string; title: string; price: string; currency: string; condition: string; status: string; country: string; city: string; published_at: string | null;
  category: string; brand: string; model: string; hakio_id: string; statuses: Statuses; photos: string[]; description?: string; attributes?: Record<string, string | number>; specification_sections?: { name: string; items: { key: string; label: string; value: string | number }[] }[];
  seller: { username: string; display_name: string; rating: { average: number | null; count: number } }; is_mine?: boolean; suspended_reason?: string; product_id?: string; payout_phone?: string; ownership_verification_required?: boolean;
}
export interface OrderT {
  id: string; listing_id: string; title: string; hakio_id: string; price: string; currency: string; status: string; payment_mode: string; role: "buyer" | "seller";
  buyer: string; seller: string; cancel_reason: string; created_at: string; reviewed: boolean; serial_hint: { kind: string; masked: string }[];
  payment?: { status: string; provider: string; seller_payout_status?: string; seller_payout_failure_reason?: string } | null; upfront_available?: boolean;
}
export interface TransferT { id: string; product_id: string; hakio_id: string; product: string; from: string | null; to: string | null; status: string; direction: "in" | "out"; note: string; expires_at: string; block_reason: string }
export interface Plan { id: number; code: string; name: string; description: string; amount: string; currency: string; interval: string; max_org_products: number }
export interface PaymentT { id: string; purpose: string; provider: string; amount: string; currency: string; status: string; failure_reason: string; receipt: string; created_at: string; refunds: { id: string; status: string; amount: string }[] }
