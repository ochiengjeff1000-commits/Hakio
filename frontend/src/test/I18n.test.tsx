import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { AuthProvider } from "../context/AuthContext";
import { LanguageSwitcher } from "../components/LanguageSwitcher";
import { AIExplain, SupportChat } from "../components/AIBits";
import { StatusGrid } from "../components/Statuses";
import { CURATED, I18nProvider, useT } from "../i18n";
import Landing from "../pages/Landing";
import Scan, { extractHakioId } from "../pages/Scan";
import { ME, anonymousRefresh, err, mockFetch } from "./helpers";
import en from "../i18n/en.json";

const bundle = (code: string): Record<string, string> => JSON.parse(readFileSync(join(__dirname, `../i18n/locales/${code}.json`), "utf8"));
const walk = (d: string): string[] => readdirSync(d).flatMap((f) => { const p = join(d, f); return statSync(p).isDirectory() ? (["test", "locales"].includes(f) ? [] : walk(p)) : /\.tsx?$/.test(f) ? [p] : []; });
const placeholders = (s: string) => (s.match(/\{\w+\}/g) ?? []).sort().join();

describe("translation catalogues", () => {
  it("ships hand-written bundles for the main languages", () => {
    expect([...CURATED].sort()).toEqual(["ar", "es", "fr", "hi", "pt", "sw"]);
  });
  it("en.json contains every string used in the code (run `node scripts-extract.mjs` after adding text)", () => {
    const used = new Set<string>();
    for (const f of walk(join(__dirname, ".."))) for (const m of readFileSync(f, "utf8").matchAll(/\btt?\(\s*(["'])((?:\\.|(?!\1)[^\\])*)\1/g)) used.add(JSON.parse(`"${m[2].replace(/\\'/g, "'").replace(/"/g, '\\"').replace(/\\\\"/g, '\\"')}"`));
    expect([...used].filter((k) => !(k in en))).toEqual([]);
  });
  it.each([...["sw", "fr", "es", "pt", "ar", "hi"]])("%s has every key, translated, with placeholders intact", (code) => {
    const b = bundle(code);
    expect(Object.keys(en).filter((k) => !b[k])).toEqual([]);
    for (const k of Object.keys(en)) expect(placeholders(b[k]), `${code}: ${k}`).toBe(placeholders(k));
    const untranslated = Object.keys(en).filter((k) => b[k] === k && !/^HAKIO |^Staff|^Open$|^Orders$|^Status$|^Type$/.test(k));
    expect(untranslated.length).toBeLessThan(8);
  });
});

function Probe() { const t = useT(); return <p>{t("Sign in")}|{t("Welcome, {name}", { name: "Amina" })}</p>; }
const app = (ui: JSX.Element, lang?: string) => render(<MemoryRouter><I18nProvider initial={lang}><AuthProvider>{ui}</AuthProvider></I18nProvider></MemoryRouter>);

describe("language switching", () => {
  beforeEach(() => { localStorage.clear(); });
  it("shows English by default and substitutes parameters", async () => {
    mockFetch(() => anonymousRefresh);
    app(<Probe />, "en");
    expect(await screen.findByText("Sign in|Welcome, Amina")).toBeInTheDocument();
  });
  it("switches the interface to a shipped language and sets <html lang>", async () => {
    mockFetch(() => anonymousRefresh);
    app(<Probe />, "fr");
    expect(await screen.findByText("Se connecter|Bienvenue, Amina")).toBeInTheDocument();
    expect(document.documentElement.lang).toBe("fr");
    expect(document.documentElement.dir).toBe("ltr");
  });
  it("flips the whole page to right-to-left for Arabic", async () => {
    mockFetch(() => anonymousRefresh);
    app(<Landing />, "ar");
    expect(await screen.findByText("اعرفه.")).toBeInTheDocument();
    await waitFor(() => expect(document.documentElement.dir).toBe("rtl"));
  });
  it("re-renders a real page in the chosen language", async () => {
    mockFetch(() => anonymousRefresh);
    app(<Landing />, "sw");
    expect(await screen.findByText("Ijue.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Fungua akaunti ya kibinafsi" })).toBeInTheDocument();
  });
  it("lets the user pick a language and remembers it", async () => {
    mockFetch((url) => (url.includes("/i18n/languages/") ? { body: [{ code: "en", name: "English", rtl: false }, { code: "es", name: "Español", rtl: false }] } : anonymousRefresh));
    const u = userEvent.setup();
    app(<><LanguageSwitcher /><Probe /></>, "en");
    await u.selectOptions(await screen.findByLabelText("Language"), "es");
    expect(await screen.findByText(/Iniciar sesión/)).toBeInTheDocument();
    expect(localStorage.getItem("hakio.lang")).toBe("es");
  });
  it("saves the choice to the profile when signed in", async () => {
    const { calls } = mockFetch((url, init) => (url.includes("/i18n/languages/") ? { body: [{ code: "en", name: "English", rtl: false }, { code: "fr", name: "Français", rtl: false }] }
      : url.endsWith("/auth/refresh/") ? { body: { access: "t", expires_in: 900, user: ME } } : init?.method === "PATCH" ? { body: ME } : undefined));
    const u = userEvent.setup();
    app(<LanguageSwitcher />, "en");
    await waitFor(() => expect((screen.getByLabelText("Language") as HTMLSelectElement).options.length).toBe(2));
    await u.selectOptions(screen.getByLabelText("Language"), "fr");
    await waitFor(() => expect(calls.some((c) => c.url.endsWith("/account/profile/") && JSON.parse(String(c.init!.body)).preferred_language === "fr")).toBe(true));
  });
  it("uses a server-generated bundle for other languages and says it's machine translated", async () => {
    mockFetch((url) => (url.endsWith("/i18n/yo/") ? { body: { language: "yo", machine_translated: true, strings: { "Sign in": "Wọlé" } } } : anonymousRefresh));
    app(<><Probe /><LanguageSwitcher /></>, "yo");
    expect(await screen.findByText(/Wọlé/)).toBeInTheDocument();
    expect(await screen.findByText(/Machine-translated/)).toBeInTheDocument();
  });
  it("falls back to English instead of breaking when a language isn't available", async () => {
    mockFetch((url) => (url.endsWith("/i18n/zu/") ? err(404, "translation_unavailable", "x") : anonymousRefresh));
    app(<Probe />, "zu");
    expect(await screen.findByText(/Sign in/)).toBeInTheDocument();
  });
  it("shows status words in the chosen language without ever saying a bare 'verified' for security", async () => {
    mockFetch(() => anonymousRefresh);
    app(<StatusGrid s={{ identity: "UNVERIFIED", authenticity: "NOT_ASSESSED", ownership: "CLAIMED", security: "CLEAR" }} compact />, "fr");
    expect(await screen.findByText("Non évalué")).toBeInTheDocument();
    expect(screen.getByText("Aucun problème")).toBeInTheDocument();
    expect(screen.getByText("Revendiqué")).toBeInTheDocument();
  });
});

describe("QR scanning", () => {
  it("pulls the HAKIO ID out of a passport URL or a bare ID, and ignores anything else", () => {
    expect(extractHakioId("https://app.example.com/p/hko-avj2-dca1-mpve")).toBe("HKO-AVJ2-DCA1-MPVE");
    expect(extractHakioId("HKO-AVJ2-DCA1-MPVE")).toBe("HKO-AVJ2-DCA1-MPVE");
    expect(extractHakioId("https://example.com/other")).toBeNull();
    expect(extractHakioId("HKO-AVJ2-DCA1")).toBeNull();
  });
  it("explains clearly when the browser can't scan and offers typing instead", async () => {
    mockFetch(() => anonymousRefresh);
    const u = userEvent.setup();
    app(<Scan />, "en");
    await u.click(await screen.findByRole("button", { name: "Start scanning" }));
    expect(await screen.findByText(/can't scan QR codes/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Type the HAKIO ID instead" })).toHaveAttribute("href", "/check");
  });
});

describe("AI controls appear only when the server has AI configured", () => {
  const off = { body: { configured: false, evidence_processing: false, features: {} } };
  const on = { body: { configured: true, evidence_processing: false, features: { passport_explain: true, support: true } } };
  it("hides the explainer and help assistant when AI is off", async () => {
    mockFetch((url) => (url.includes("/ai/status/") ? off : anonymousRefresh));
    app(<><AIExplain code="HKO-A" lang="en" /><SupportChat lang="en" /></>, "en");
    await new Promise((r) => setTimeout(r, 50));
    expect(screen.queryByText("Explain")).toBeNull();
    expect(screen.queryByRole("button", { name: "Help" })).toBeNull();
  });
  it("explains a passport in the viewer's language, labelled as AI-generated", async () => {
    const { calls } = mockFetch((url) => (url.includes("/ai/status/") ? on : url.includes("/ai/passport-explain/") ? { body: { headline: "Not yet checked", points: ["Nobody has examined it."], before_you_buy: ["Compare the ID."], note: "x", language: "sw" } } : anonymousRefresh));
    const u = userEvent.setup();
    app(<AIExplain code="HKO-A" lang="sw" />, "en");
    await u.click(await screen.findByRole("button", { name: "Explain" }));
    expect(await screen.findByText("Not yet checked")).toBeInTheDocument();
    expect(screen.getByText("AI-generated.")).toBeInTheDocument();
    expect(JSON.parse(String(calls.find((c) => c.url.includes("passport-explain"))!.init!.body))).toEqual({ hakio_id: "HKO-A", language: "sw" });
  });
  it("help assistant shows grounded answers and an honest fallback when nothing matches", async () => {
    let n = 0;
    mockFetch((url) => (url.includes("/ai/status/") ? on : url.includes("/ai/support/") ? { body: ++n === 1 ? { answer: "Open My products.", grounded: true, note: "" } : { answer: null, grounded: false, note: "I couldn't find that in HAKIO's help articles." } } : anonymousRefresh));
    const u = userEvent.setup();
    app(<SupportChat lang="en" />, "en");
    await u.click(await screen.findByRole("button", { name: "Help" }));
    await u.type(screen.getByLabelText("Your question"), "How do I register?{Enter}");
    expect(await screen.findByText("Open My products.")).toBeInTheDocument();
    await u.type(screen.getByLabelText("Your question"), "Something unrelated entirely{Enter}");
    expect(await screen.findByText(/couldn't find that/)).toBeInTheDocument();
  });
});
