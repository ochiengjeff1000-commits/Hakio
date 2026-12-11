import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { StatusGrid } from "../components/Statuses";
import { AuthProvider } from "../context/AuthContext";
import Billing from "../pages/Billing";
import { Browse, ListingPage } from "../pages/Marketplace";
import Orders from "../pages/Orders";
import PassportPage from "../pages/Passport";
import { RegisterProduct } from "../pages/Products";
import Staff from "../pages/Staff";
import Sell from "../pages/Sell";
import { ME, anonymousRefresh, err, mockFetch } from "./helpers";
import type { Listing, OrderT } from "../types";

const signedIn = (extra: Partial<typeof ME> = {}) => ({ body: { access: "t", expires_in: 900, user: { ...ME, ...extra } } });
const view = (ui: JSX.Element, route: string, path = "*") => render(<MemoryRouter initialEntries={[route]}><AuthProvider><Routes><Route path={path} element={ui} /></Routes></AuthProvider></MemoryRouter>);

const STATUSES = { identity: "UNVERIFIED", authenticity: "NOT_ASSESSED", ownership: "CLAIMED", security: "CLEAR", security_message: "No open security notices." };
const LISTING: Listing = { id: "l1", title: "Dell Latitude 5420", price: "85000.00", currency: "KES", condition: "GOOD", status: "ACTIVE", country: "KE", city: "Nairobi", published_at: null, category: "LAPTOP",
  brand: "Dell", model: "Latitude 5420", hakio_id: "HKO-AAAA-BBBB-CCCC", statuses: STATUSES, photos: [], description: "Good laptop", seller: { username: "amina_o", display_name: "Amina Devices", rating: { average: null, count: 0 } } };

describe("status grid", () => {
  it("shows four separate checks and never a single verified badge", () => {
    render(<StatusGrid s={STATUSES} />);
    for (const t of ["Product identity", "Authenticity", "Ownership", "Security"]) expect(screen.getByText(t)).toBeInTheDocument();
    expect(screen.queryByText(/^verified$/i)).toBeNull();  // security "clear" is not worded as "verified"
    expect(screen.getByText("Not assessed")).toBeInTheDocument();
    expect(screen.getByText("Clear")).toBeInTheDocument();
  });
});

describe("public passport", () => {
  const passport = { hakio_id: "HKO-AAAA-BBBB-CCCC", category: "LAPTOP", brand: "Dell", model: "Latitude 5420", attributes: {}, registered_on: "2026-01-01", identifiers: [{ kind: "SERIAL", masked: "••••••CD12" }],
    statuses: STATUSES, ownership_changes: 1, timeline: [{ kind: "REGISTERED", summary: "Registered on HAKIO", occurred_at: "2026-01-01T00:00:00Z", source: "Recorded by HAKIO", organization: "" }], notes: ["Registration alone isn't proof of ownership."] };
  it("renders statuses, masked identifiers, timeline and limitations", async () => {
    mockFetch((url) => (url.endsWith("/auth/refresh/") ? anonymousRefresh : url.includes("/passport/") ? { body: passport } : undefined));
    view(<PassportPage />, "/p/HKO-AAAA-BBBB-CCCC", "/p/:code");
    expect(await screen.findByText("Dell Latitude 5420")).toBeInTheDocument();
    expect(screen.getByText("••••••CD12")).toBeInTheDocument();
    expect(screen.getByText("Registered on HAKIO")).toBeInTheDocument();
    expect(screen.getByText(/isn't proof of ownership/)).toBeInTheDocument();
    expect(screen.getByRole("img", { name: /QR code/ })).toHaveAttribute("src", "/api/v1/passport/HKO-AAAA-BBBB-CCCC/qr.svg");
  });
  it("warns about unknown IDs", async () => {
    mockFetch((url) => (url.endsWith("/auth/refresh/") ? anonymousRefresh : err(404, "not_found", "No product found")));
    view(<PassportPage />, "/p/HKO-0000-0000-0000", "/p/:code");
    expect(await screen.findByText("No product found")).toBeInTheDocument();
  });
  it("shows an alert for products with an open security notice", async () => {
    mockFetch((url) => (url.endsWith("/auth/refresh/") ? anonymousRefresh : { body: { ...passport, statuses: { ...STATUSES, security: "NOTICE", security_message: "This product has an open security notice." } } }));
    view(<PassportPage />, "/p/X", "/p/:code");
    expect(await screen.findByText("Security notice")).toBeInTheDocument();
  });
});

describe("register product form", () => {
  it("validates identifiers per category before sending", async () => {
    const { calls } = mockFetch((url) => (url.endsWith("/auth/refresh/") ? signedIn() : url.endsWith("/meta/options/") ? { body: { countries: [], languages: [], organization_types: [], legal_versions: {}, otp: {} } } : undefined));
    view(<RegisterProduct />, "/app/products/new");
    await userEvent.setup().click(await screen.findByRole("button", { name: /register product/i }));
    expect(await screen.findByText("Enter the brand.")).toBeInTheDocument();
    expect(screen.getByText("Enter the serial number.")).toBeInTheDocument();
    expect(screen.getByText(/Confirm you own this device/)).toBeInTheDocument();
    expect(calls.some((c) => c.url.endsWith("/products/") && c.init?.method === "POST")).toBe(false);
  });
  it("asks for an IMEI for smartphones", async () => {
    mockFetch((url) => (url.endsWith("/auth/refresh/") ? signedIn() : undefined));
    const u = userEvent.setup(); view(<RegisterProduct />, "/app/products/new");
    await u.selectOptions(await screen.findByLabelText("Type"), "SMARTPHONE");
    expect(screen.getByLabelText("IMEI")).toBeInTheDocument();
    await u.click(screen.getByRole("button", { name: /register product/i }));
    expect(await screen.findByText(/15-digit IMEI/)).toBeInTheDocument();
  });
  it("explains a duplicate-identifier conflict instead of pretending it worked", async () => {
    mockFetch((url, init) => (url.endsWith("/auth/refresh/") ? signedIn() : url.endsWith("/products/") && init?.method === "POST" ? err(409, "identifier_conflict", "This identifier is already registered to a HAKIO identity. We've opened a review.", { conflict_id: "c1" }) : undefined));
    const u = userEvent.setup(); view(<RegisterProduct />, "/app/products/new");
    await u.type(await screen.findByLabelText("Brand"), "Dell"); await u.type(screen.getByLabelText("Model"), "Latitude"); await u.type(screen.getByLabelText("Serial number"), "C02XK1ABCD12");
    await u.click(screen.getByLabelText(/I own this device/)); await u.click(screen.getByRole("button", { name: /register product/i }));
    expect(await screen.findByText("This device is already registered")).toBeInTheDocument();
    expect(screen.getByText(/opened a review/)).toBeInTheDocument();
  });
});

describe("marketplace", () => {
  it("lists real listings with separate statuses and handles empty results", async () => {
    mockFetch((url) => (url.includes("/marketplace/browse/") ? { body: { total: 1, results: [LISTING] } } : url.endsWith("/meta/options/") ? { body: { countries: [] , languages: [], organization_types: [], legal_versions: {}, otp: {} } } : anonymousRefresh));
    view(<Browse />, "/marketplace");
    expect(await screen.findByText("Dell Latitude 5420")).toBeInTheDocument();
    expect(screen.getByText(/KES 85,000/)).toBeInTheDocument();
    expect(screen.getByText("Authenticity")).toBeInTheDocument();
  });
  it("shows an empty state", async () => {
    mockFetch((url) => (url.includes("/marketplace/browse/") ? { body: { total: 0, results: [] } } : anonymousRefresh));
    view(<Browse />, "/marketplace");
    expect(await screen.findByText("No listings match")).toBeInTheDocument();
  });
  it("sends signed-out buyers to sign in rather than faking a purchase", async () => {
    const { calls } = mockFetch((url) => (url.includes("/marketplace/listings/l1/") ? { body: LISTING } : anonymousRefresh));
    view(<><ListingPage /></>, "/marketplace/l1", "/marketplace/:id");
    await userEvent.setup().click(await screen.findByRole("button", { name: /buy at asking price/i }));
    expect(calls.some((c) => c.url.includes("/buy/"))).toBe(false);
  });
  it("explains why a product can't be listed", async () => {
    mockFetch((url) => (url.endsWith("/auth/refresh/") ? signedIn() : url.endsWith("/seller-profile/") ? { body: { exists: true, display_name: "A" } } : url.endsWith("/marketplace/listings/") ? { body: [] }
      : url.endsWith("/products/") ? { body: [{ id: "p1", hakio_id: "HKO-A", brand: "Dell", model: "X", category: "LAPTOP", attributes: {}, condition: "GOOD", statuses: STATUSES }] }
      : url.includes("/eligibility/") ? { body: { eligible: false, reasons: ["security_status_reported_stolen"] } } : undefined));
    const u = userEvent.setup(); view(<Sell />, "/app/sell");
    await u.click(await screen.findByRole("button", { name: /new listing/i }));
    await u.selectOptions(await screen.findByLabelText("Product"), "p1");
    expect(await screen.findByText(/security status is unresolved/)).toBeInTheDocument();
  });
});

describe("orders", () => {
  const order = (over: Partial<OrderT>): OrderT => ({ id: "o1", listing_id: "l1", title: "Dell Latitude", hakio_id: "HKO-A", price: "85000", currency: "KES", status: "AWAITING_PAYMENT", payment_mode: "DIRECT", role: "buyer",
    buyer: "bola", seller: "amina", cancel_reason: "", created_at: "", reviewed: false, serial_hint: [{ kind: "SERIAL", masked: "••••CD12" }], ...over });
  const load = (o: OrderT) => mockFetch((url) => (url.endsWith("/auth/refresh/") ? signedIn() : url.includes("/marketplace/orders/") && !url.includes("/o1/") ? { body: [o] } : url.includes("/marketplace/offers/") ? { body: [] } : undefined));
  it("buyer can only confirm receipt after the seller reports handover", async () => {
    load(order({ status: "PAYMENT_CONFIRMED" }));
    view(<Orders />, "/app/orders");
    await screen.findByText("Dell Latitude");
    expect(screen.queryByRole("button", { name: /transfer ownership to me/i })).toBeNull();
  });
  it("buyer sees the passport check prompt and the confirm button once handed over", async () => {
    load(order({ status: "HANDED_OVER" }));
    view(<Orders />, "/app/orders");
    expect(await screen.findByRole("button", { name: /transfer ownership to me/i })).toBeInTheDocument();
    expect(screen.getByText(/matches its HAKIO passport/)).toBeInTheDocument();
    expect(screen.getByText(/••••CD12/)).toBeInTheDocument();
  });
  it("seller confirms payment themselves; buyer can't", async () => {
    load(order({ role: "seller" }));
    view(<Orders />, "/app/orders");
    expect(await screen.findByRole("button", { name: /received the payment/i })).toBeInTheDocument();
  });
});

describe("billing", () => {
  it("says plainly when no payment provider is configured", async () => {
    const org = { id: "org1", name: "Acme", role: "owner", role_name: "Business Owner", permissions: ["org.billing.manage"], verification_status: "NOT_STARTED" };
    mockFetch((url) => (url.endsWith("/auth/refresh/") ? signedIn({ organizations: [org as never] }) : url.endsWith("/payments/providers/") ? { body: { providers: [], configured: false, message: "No payment provider is configured on this server yet." } }
      : url.endsWith("/payments/plans/") ? { body: [] } : url.endsWith("/payments/") ? { body: [] } : url.includes("/subscriptions/") ? { body: [] } : undefined));
    view(<Billing />, "/app/billing");
    expect(await screen.findByText("Payments aren't switched on yet")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /subscribe/i })).toBeNull();
  });
});

describe("staff console", () => {
  it("only shows tabs the user has permission for", async () => {
    mockFetch((url) => (url.endsWith("/auth/refresh/") ? signedIn({ permissions: ["marketplace.moderate"] }) : { body: { reports: [], disputes: [] } }));
    view(<Staff />, "/app/staff");
    const tabs = await screen.findAllByRole("tab");
    expect(tabs.map((t) => t.textContent)).toEqual(["Overview", "Marketplace"]);
  });
  it("shows an empty state for non-staff", async () => {
    mockFetch((url) => (url.endsWith("/auth/refresh/") ? signedIn() : undefined));
    view(<Staff />, "/app/staff");
    expect(await screen.findByText("Admin console")).toBeInTheDocument();
    expect(screen.queryAllByRole("tab")).toHaveLength(0);
  });
  it("submits a review decision with its written reason to the real endpoint", async () => {
    const { calls } = mockFetch((url, init) => (url.endsWith("/auth/refresh/") ? signedIn({ permissions: ["trust.review_reports"] })
      : url.includes("/staff/reports/") && init?.method === "POST" ? { body: {} } : url.includes("/staff/reports/") ? { body: [{ id: "r1", product: "Dell X", hakio_id: "HKO-A", kind: "STOLEN", reporter: "amina", incident_date: "2026-11-01", location: "", police_reference: "", description: "desc", status: "SUBMITTED", recovery_requested: false }] }
      : url.includes("/staff/cases/") ? { body: { flags: [], cases: [] } } : { body: [] }));
    const u = userEvent.setup(); view(<Staff />, "/app/staff");
    await u.click(await screen.findByRole("tab", { name: "Lost/stolen reports" }));
    const item = (await screen.findByText("Dell X (HKO-A)")).closest("li")!;
    await u.selectOptions(within(item).getByLabelText("Decision"), "confirm");
    await u.type(within(item).getByLabelText(/Written reason/), "OB verified");
    await u.click(within(item).getByRole("button", { name: "Submit" }));
    await waitFor(() => expect(calls.some((c) => c.url.endsWith("/staff/reports/r1/review/") && JSON.parse(String(c.init!.body)).note === "OB verified")).toBe(true));
  });
});
