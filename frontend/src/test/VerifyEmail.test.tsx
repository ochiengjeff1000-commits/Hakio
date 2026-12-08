import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import VerifyEmail from "../pages/VerifyEmail";
import { ME, anonymousRefresh, err, mockFetch, renderAt } from "./helpers";

const META = { countries: [], languages: [], organization_types: [], legal_versions: {}, otp: { length: 6, ttl_minutes: 10, resend_cooldown_seconds: 60 } };
const setup = (verify: () => any, resend?: () => any, state: any = { email: "amina@example.com", cooldown: 60 }) => {
  const m = mockFetch((url) => {
    if (url.endsWith("/auth/refresh/")) return anonymousRefresh;
    if (url.endsWith("/meta/options/")) return { body: META };
    if (url.endsWith("/auth/verify-email/")) return verify();
    if (url.endsWith("/auth/resend-otp/")) return resend?.();
  });
  renderAt(<VerifyEmail />, { path: "/verify-email", route: "/verify-email", state });
  return m;
};
const type = async (code: string) => { await userEvent.setup().keyboard(code); };

describe("email OTP screen", () => {
  it("shows the waiting state with the address and a resend countdown", async () => {
    setup(() => ({}));
    expect(await screen.findByText(/amina@example.com/)).toBeInTheDocument();
    expect(screen.getByText(/Resend available in \d+s/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /confirm email/i })).toBeDisabled();
  });
  it("verifies automatically on the sixth digit and continues to the dashboard", async () => {
    const { calls } = setup(() => ({ body: { access: "tok", expires_in: 900, user: ME } }));
    await screen.findByText(/amina@example.com/); await type("123456");
    expect(await screen.findByText(/Email confirmed/)).toBeInTheDocument();
    expect(JSON.parse(String(calls.find((c) => c.url.endsWith("/verify-email/"))!.init!.body))).toEqual({ email: "amina@example.com", code: "123456" });
    await waitFor(() => expect(screen.getByTestId("loc")).toHaveTextContent("/app"), { timeout: 3000 });
  });
  it("shows an incorrect-code error and clears the boxes", async () => {
    setup(() => err(400, "invalid_code"));
    await screen.findByText(/amina@example.com/); await type("111111");
    expect(await screen.findByText(/isn't correct/)).toBeInTheDocument();
    expect((screen.getByLabelText("Digit 1 of 6") as HTMLInputElement).value).toBe("");
  });
  it("shows the expired state", async () => {
    setup(() => err(400, "code_expired"));
    await screen.findByText(/amina@example.com/); await type("111111");
    expect(await screen.findByText(/has expired/)).toBeInTheDocument();
  });
  it("shows the too-many-attempts state and disables entry", async () => {
    setup(() => err(429, "too_many_attempts"));
    await screen.findByText(/amina@example.com/); await type("111111");
    expect(await screen.findByText(/Too many incorrect attempts/)).toBeInTheDocument();
    expect(screen.getByLabelText("Digit 1 of 6")).toBeDisabled();
  });
  it("starts in the delivery-failed state and lets the user resend immediately", async () => {
    setup(() => ({}), () => ({ status: 202, body: { cooldown_seconds: 60 } }), { email: "amina@example.com", deliveryFailed: true });
    expect(await screen.findByText(/couldn't send the email/)).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole("button", { name: /resend code/i }));
    expect(await screen.findByText(/sent a new code/)).toBeInTheDocument();
    expect(screen.getByText(/Resend available in/)).toBeInTheDocument();
  });
  it("reports delivery failure on resend", async () => {
    setup(() => ({}), () => err(503, "email_delivery_failed"), { email: "amina@example.com", cooldown: 0 });
    await userEvent.setup().click(await screen.findByRole("button", { name: /resend code/i }));
    expect(await screen.findByText(/couldn't send the email/)).toBeInTheDocument();
  });
  it("counts the cooldown down to a usable resend button", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    setup(() => ({}), undefined, { email: "amina@example.com", cooldown: 3 });
    await screen.findByText(/Resend available in 3s/);
    for (let i = 0; i < 4; i++) await act(async () => { await vi.advanceTimersByTimeAsync(1000); });
    expect(screen.getByRole("button", { name: /resend code/i })).toBeInTheDocument();
    vi.useRealTimers();
  });
  it("asks the user to start over when there's no email context", async () => {
    setup(() => ({}), undefined, {});
    expect(await screen.findByText(/Start from sign-up or sign-in/)).toBeInTheDocument();
  });
});
