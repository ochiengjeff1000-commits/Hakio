import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { RequireAuth } from "../components/RouteGuards";
import { useAuth } from "../context/AuthContext";
import Login from "../pages/Login";
import { ApiError, api, getAccessToken, refreshSession, setAccessToken } from "../services/api";
import { ME, anonymousRefresh, err, mockFetch, renderAt } from "./helpers";

function Who() { const { user, state } = useAuth(); return <div>{state}:{user?.username ?? "none"}</div>; }

describe("authentication persistence", () => {
  it("restores the session on page load from the refresh cookie", async () => {
    mockFetch((url) => (url.endsWith("/auth/refresh/") ? { body: { access: "tok", expires_in: 900, user: ME } } : undefined));
    renderAt(<Who />);
    expect(await screen.findByText("authenticated:amina_o")).toBeInTheDocument();
    expect(getAccessToken()).toBe("tok");
  });
  it("stays anonymous when there is no valid refresh cookie", async () => {
    mockFetch(() => anonymousRefresh);
    renderAt(<Who />);
    expect(await screen.findByText("anonymous:none")).toBeInTheDocument();
  });
  it("sends anonymous visitors from protected routes to sign-in", async () => {
    mockFetch(() => anonymousRefresh);
    renderAt(<RequireAuth />, { path: "/app", route: "/app" });
    await waitFor(() => expect(screen.getByTestId("loc")).toHaveTextContent("/login"));
  });
  it("shows a loading state while the session is being restored", () => {
    mockFetch(() => new Promise(() => {}) as any);
    renderAt(<RequireAuth />, { path: "/app", route: "/app" });
    expect(screen.getByRole("status", { name: /loading hakio/i })).toBeInTheDocument();
  });
});

describe("api client token handling", () => {
  it("refreshes once and retries when an access token has expired", async () => {
    setAccessToken("old"); let n = 0;
    const { calls } = mockFetch((url) => {
      if (url.endsWith("/auth/refresh/")) return { body: { access: "new", expires_in: 900, user: ME } };
      if (url.endsWith("/account/me/")) return ++n === 1 ? err(401, "token_not_valid") : { body: ME };
    });
    const me = await api.get("/account/me/");
    expect(me.username).toBe("amina_o");
    expect(calls.filter((c) => c.url.endsWith("/auth/refresh/"))).toHaveLength(1);
    expect((calls[calls.length - 1].init!.headers as Record<string, string>).Authorization).toBe("Bearer new");
  });
  it("never runs two refreshes at the same time", async () => {
    const { calls } = mockFetch((url) => (url.endsWith("/auth/refresh/") ? { body: { access: "a", expires_in: 900, user: ME } } : undefined));
    await Promise.all([refreshSession(), refreshSession(), refreshSession()]);
    expect(calls.filter((c) => c.url.endsWith("/auth/refresh/"))).toHaveLength(1);
  });
  it("turns API errors into typed errors", async () => {
    mockFetch(() => err(400, "validation_error", "bad", { email: ["Enter a valid email."] }));
    await expect(api.post("/x/", {}, false)).rejects.toMatchObject({ code: "validation_error", fieldErrors: { email: "Enter a valid email." } });
    await expect(api.post("/x/", {}, false)).rejects.toBeInstanceOf(ApiError);
  });
});

describe("login form", () => {
  it("requires both fields", async () => {
    mockFetch(() => anonymousRefresh); renderAt(<Login />, { path: "/login" });
    await userEvent.setup().click(screen.getByRole("button", { name: /sign in/i }));
    expect(await screen.findByText(/Enter your email or username and your password/)).toBeInTheDocument();
  });
  it("shows the server's error for bad credentials", async () => {
    mockFetch((url) => (url.endsWith("/auth/login/") ? err(401, "invalid_credentials", "Incorrect email/username or password.") : anonymousRefresh));
    const u = userEvent.setup(); renderAt(<Login />, { path: "/login" });
    await u.type(screen.getByLabelText("Email or username"), "amina_o"); await u.type(screen.getByLabelText("Password"), "wrong");
    await u.click(screen.getByRole("button", { name: /sign in/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Incorrect email/username or password.");
  });
  it("shows the lockout message", async () => {
    mockFetch((url) => (url.endsWith("/auth/login/") ? err(429, "login_locked", "Too many failed sign-in attempts. Try again in 15 minutes.") : anonymousRefresh));
    const u = userEvent.setup(); renderAt(<Login />, { path: "/login" });
    await u.type(screen.getByLabelText("Email or username"), "a"); await u.type(screen.getByLabelText("Password"), "b");
    await u.click(screen.getByRole("button", { name: /sign in/i }));
    expect(await screen.findByText(/Too many failed sign-in attempts/)).toBeInTheDocument();
  });
  it("redirects unverified accounts to the code screen", async () => {
    mockFetch((url) => (url.endsWith("/auth/login/") ? err(403, "email_not_verified", "x", { email: "amina@example.com" }) : anonymousRefresh));
    const u = userEvent.setup(); renderAt(<Login />, { path: "/login" });
    await u.type(screen.getByLabelText("Email or username"), "a"); await u.type(screen.getByLabelText("Password"), "b");
    await u.click(screen.getByRole("button", { name: /sign in/i }));
    await waitFor(() => expect(screen.getByTestId("loc")).toHaveTextContent("/verify-email"));
  });
  it("signs in and continues to the app", async () => {
    mockFetch((url) => (url.endsWith("/auth/login/") ? { body: { access: "tok", expires_in: 900, user: ME } } : anonymousRefresh));
    const u = userEvent.setup(); renderAt(<Login />, { path: "/login", route: "/login" });
    await u.type(screen.getByLabelText("Email or username"), "amina_o"); await u.type(screen.getByLabelText("Password"), "pw");
    await u.click(screen.getByRole("button", { name: /sign in/i }));
    await waitFor(() => expect(screen.getByTestId("loc")).toHaveTextContent("/app"));
    expect(getAccessToken()).toBe("tok");
  });
});
