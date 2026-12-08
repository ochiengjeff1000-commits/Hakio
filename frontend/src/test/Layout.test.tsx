import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { AuthProvider } from "../context/AuthContext";
import { AppLayout } from "../layouts/AppLayout";
import Landing from "../pages/Landing";
import Notifications from "../pages/Notifications";
import { ME, anonymousRefresh, mockFetch } from "./helpers";

const shell = (ui: JSX.Element, route = "/app") => render(
  <MemoryRouter initialEntries={[route]}><AuthProvider><Routes><Route path="/app" element={<AppLayout />}><Route index element={ui} /></Route></Routes></AuthProvider></MemoryRouter>);

describe("layout and states", () => {
  it("collapses navigation behind an accessible menu button on small screens", async () => {
    mockFetch((url) => (url.endsWith("/auth/refresh/") ? { body: { access: "t", expires_in: 900, user: ME } } : undefined));
    shell(<p>page</p>);
    const btn = await screen.findByRole("button", { name: /open menu/i });
    expect(btn).toHaveAttribute("aria-expanded", "false");
    await userEvent.setup().click(btn);
    expect(screen.getByRole("button", { name: /close menu/i })).toHaveAttribute("aria-expanded", "true");
    expect(document.getElementById("mobile-nav")).toBeTruthy();
  });
  it("labels the unread notification count", async () => {
    mockFetch((url) => (url.endsWith("/auth/refresh/") ? { body: { access: "t", expires_in: 900, user: ME } } : undefined));
    shell(<p>page</p>);
    expect((await screen.findAllByLabelText("2 unread")).length).toBeGreaterThan(0);
  });
  it("landing page offers both account types and explains the separate checks", () => {
    mockFetch(() => anonymousRefresh);
    render(<MemoryRouter><AuthProvider><Landing /></AuthProvider></MemoryRouter>);
    expect(screen.getByRole("link", { name: /personal account/i })).toHaveAttribute("href", "/register/individual");
    expect(screen.getByRole("link", { name: /register an organization/i })).toHaveAttribute("href", "/register/business");
    expect(screen.getByText(/never blurs together/i)).toBeInTheDocument();
  });
  it("notifications: loading, empty and error states", async () => {
    mockFetch((url) => (url.endsWith("/auth/refresh/") ? { body: { access: "t", expires_in: 900, user: ME } } : url.endsWith("/notifications/") ? { body: [] } : undefined));
    shell(<Notifications />);
    expect(await screen.findByText("Nothing here yet")).toBeInTheDocument();
  });
  it("notifications: shows an error when loading fails", async () => {
    mockFetch((url) => (url.endsWith("/auth/refresh/") ? { body: { access: "t", expires_in: 900, user: ME } } : url.endsWith("/notifications/") ? { status: 500, body: {} } : undefined));
    shell(<Notifications />);
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent(/couldn't load notifications/i));
  });
});
