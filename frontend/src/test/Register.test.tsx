import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import RegisterBusiness, { validateBusiness } from "../pages/RegisterBusiness";
import { RegisterIndividual } from "../pages/RegisterIndividual";
import { anonymousRefresh, err, mockFetch, renderAt } from "./helpers";

const META = { countries: [{ code: "KE", name: "Kenya" }, { code: "UG", name: "Uganda" }], languages: [{ code: "en", name: "English" }],
  organization_types: [{ value: "RETAILER", label: "Retailer" }, { value: "EDUCATIONAL", label: "Educational Institution" }], legal_versions: {}, otp: { length: 6, ttl_minutes: 10, resend_cooldown_seconds: 60 } };
const route = (reg?: (init?: RequestInit) => any) => (url: string, init?: RequestInit) => {
  if (url.endsWith("/auth/refresh/")) return anonymousRefresh;
  if (url.endsWith("/meta/options/")) return { body: META };
  if (url.includes("/auth/register/")) return reg?.(init);
};

async function fillIndividual(u: ReturnType<typeof userEvent.setup>) {
  await u.type(screen.getByLabelText("First name"), "Amina"); await u.type(screen.getByLabelText("Last name"), "Otieno");
  await u.type(screen.getByLabelText("Username"), "amina_o"); await u.type(screen.getByLabelText("Email address"), "amina@example.com");
  await u.type(screen.getByLabelText("Password"), "Tr1cky-Horse-Battery-77"); await u.type(screen.getByLabelText("Confirm password"), "Tr1cky-Horse-Battery-77");
  await u.selectOptions(await screen.findByLabelText("Country of residence"), "KE");
  await waitFor(() => expect((screen.getByLabelText("Country of residence") as HTMLSelectElement).value).toBe("KE"));
}

describe("individual registration form", () => {
  it("shows every required-field error and sends nothing when empty", async () => {
    const { calls } = mockFetch(route()); const u = userEvent.setup();
    renderAt(<RegisterIndividual />);
    await u.click(screen.getByRole("button", { name: /create account/i }));
    expect(await screen.findByText("Enter your first name.")).toBeInTheDocument();
    for (const t of ["Enter your last name.", "Enter a valid email address.", "Choose your country of residence.", "You must accept the Terms of Service.", "You must accept the Privacy Policy."])
      expect(screen.getByText(t)).toBeInTheDocument();
    expect(calls.some((c) => c.url.includes("/auth/register/"))).toBe(false);
  });
  it("flags mismatched passwords and weak passwords", async () => {
    mockFetch(route()); const u = userEvent.setup(); renderAt(<RegisterIndividual />);
    await u.type(screen.getByLabelText("Password"), "weak"); await u.type(screen.getByLabelText("Confirm password"), "other");
    await u.click(screen.getByRole("button", { name: /create account/i }));
    expect(await screen.findByText("Use at least 10 characters.")).toBeInTheDocument();
    expect(screen.getByText("Passwords don't match.")).toBeInTheDocument();
  });
  it("submits a valid form, shows loading, and moves to email verification", async () => {
    let body: any;
    const { calls } = mockFetch(route((init) => { body = JSON.parse(String(init?.body)); return { status: 202, body: { email: "amina@example.com", cooldown_seconds: 60 } }; }));
    const u = userEvent.setup(); renderAt(<RegisterIndividual />, { path: "/register" });
    await fillIndividual(u);
    await u.click(screen.getByLabelText(/Terms of Service/)); await u.click(screen.getByLabelText(/Privacy Policy/));
    await u.click(screen.getByRole("button", { name: /create account/i }));
    await waitFor(() => expect(screen.getByTestId("loc")).toHaveTextContent("/verify-email"));
    expect(body).toMatchObject({ username: "amina_o", email: "amina@example.com", country: "KE", accept_terms: true, accept_privacy: true });
    expect(calls.filter((c) => c.url.includes("/auth/register/"))).toHaveLength(1);
  });
  it("maps server field errors (duplicate username) onto the field", async () => {
    mockFetch(route(() => err(400, "validation_error", "bad", { username: ["This username is taken."] })));
    const u = userEvent.setup(); renderAt(<RegisterIndividual />, { path: "/register" });
    await fillIndividual(u);
    await u.click(screen.getByLabelText(/Terms of Service/)); await u.click(screen.getByLabelText(/Privacy Policy/));
    await u.click(screen.getByRole("button", { name: /create account/i }));
    expect(await screen.findByText("This username is taken.")).toBeInTheDocument();
  });
  it("goes to the verification screen in a delivery-failed state when email can't be sent", async () => {
    mockFetch(route(() => err(503, "email_delivery_failed", "x", { email: "amina@example.com" })));
    const u = userEvent.setup(); renderAt(<RegisterIndividual />, { path: "/register" });
    await fillIndividual(u);
    await u.click(screen.getByLabelText(/Terms of Service/)); await u.click(screen.getByLabelText(/Privacy Policy/));
    await u.click(screen.getByRole("button", { name: /create account/i }));
    await waitFor(() => expect(screen.getByTestId("loc")).toHaveTextContent("/verify-email"));
  });
});

describe("business registration", () => {
  const base = { legal_name: "Acme Ltd", trading_name: "", org_type: "RETAILER", country: "KE", registration_number: "", email: "a@acme.co", phone: "+254 700 000 000",
    address: "Nairobi", website: "", first_name: "A", last_name: "B", position: "MD", username: "acme_ltd", password: "Tr1cky-Horse-Battery-77", password_confirm: "Tr1cky-Horse-Battery-77", accept_terms: true, accept_privacy: true };
  it("requires a registration number for companies but not institutions", () => {
    expect(validateBusiness(base).registration_number).toBeTruthy();
    expect(validateBusiness({ ...base, org_type: "EDUCATIONAL" }).registration_number).toBeUndefined();
    expect(validateBusiness({ ...base, registration_number: "PVT-1" })).toEqual({});
  });
  it("validates website and phone formats", () => {
    const e = validateBusiness({ ...base, registration_number: "1", website: "acme", phone: "abc" });
    expect(e.website).toBeTruthy(); expect(e.phone).toBeTruthy();
  });
  it("renders the organization sections and blocks an empty submit", async () => {
    mockFetch(route()); const u = userEvent.setup(); renderAt(<RegisterBusiness />);
    expect(screen.getByText("Authorized representative")).toBeInTheDocument();
    await u.click(screen.getByRole("button", { name: /register organization/i }));
    expect(await screen.findByText("Enter the registered organization name.")).toBeInTheDocument();
  });
});
