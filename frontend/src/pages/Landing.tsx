import { Link } from "react-router-dom";
import { tt, useT } from "../i18n";

const STEPS = [tt("Register a product"), tt("Create its passport"), tt("Record its journey"), tt("Transfer with care")];
const SEPARATE = [
  [tt("Account email"), tt("Your contact address is confirmed by a code we email you.")],
  [tt("Identity"), tt("Who you are as a person. Collected only when a transaction or rule requires it.")],
  [tt("Product identity"), tt("Which physical device a HAKIO record refers to.")],
  [tt("Ownership"), tt("Who holds a device. Registering a product is not proof of owning it.")],
  [tt("Security status"), tt("Clear, lost, stolen or disputed. Reports are reviewed before they count as fact.")],
];
const AREAS = [
  [tt("HAKIO Identity"), tt("Register laptops and phones, get a permanent HAKIO ID, a digital passport and a QR code."), "/app/products/new"],
  [tt("HAKIO Trust"), tt("Duplicate-identifier checks, lost and stolen reports, reviews and appeals."), "/check"],
  [tt("HAKIO Lifecycle"), tt("Supply-chain facts from verified organizations, repairs, warranty and ownership history."), "/check"],
  [tt("HAKIO Marketplace"), tt("Buy and sell with every listing tied to its product's identity and security status."), "/marketplace"],
  [tt("HAKIO Commerce"), tt("Business plans paid by M-Pesa or card where the operator has enabled a provider."), "/app/billing"],
];
const FEATURES = [
  { title: tt("A digital identity for every device"), body: tt("Give a laptop or smartphone a persistent HAKIO ID, separate from its manufacturer serial number or IMEI."), image: "/images/laptop.webp", alt: tt("Laptop on a clean desk") },
  { title: tt("A clearer picture before you buy"), body: tt("Review available product details, separate verification statuses and recorded lifecycle events before making a decision."), image: "/images/smartphone.webp", alt: tt("Smartphone product close-up") },
  { title: tt("A record that can move with the product"), body: tt("Keep a product's identity while ownership changes and eligible repairs or other lifecycle events are recorded."), image: "/images/lab.webp", alt: tt("Technician working with electronics") },
];

export default function Landing() {
  const t = useT();
  return (
    <>
      <section className="hakio-hero">
        <div className="mx-auto max-w-7xl px-5 sm:px-8">
          <div className="hakio-hero-inner">
            <div className="relative z-10">
              <span className="hakio-eyebrow">{t("Product identity · Trust · Lifecycle")}</span>
              <h1 className="mt-6">{t("Every product has a story.")} <em>{t("Make yours verifiable.")}</em></h1>
              <p className="mt-6 max-w-xl text-base leading-8 sm:text-lg">{t("HAKIO gives laptops and smartphones a lasting identity, so buyers, owners and businesses can check a device's story before they trust it.")}</p>
              <div className="mt-8 flex flex-wrap gap-3">
                <Link to="/register/individual" className="hero-primary">{t("Create a personal account")}</Link>
                <Link to="/register/business" className="hero-secondary">{t("Register an organization")}</Link>
                <Link to="/marketplace" className="hero-secondary">{t("Explore marketplace")}</Link>
              </div>
              <div className="mt-6 flex flex-wrap gap-x-6 gap-y-2 text-xs font-semibold text-white/65">
                <span>{t("Persistent product identity")}</span><span>{t("QR-enabled passport")}</span><span>{t("Ownership history")}</span>
              </div>
              <p className="mt-5 text-sm text-white/65">{t("Already registered?")} <Link className="font-bold text-emerald-200 underline" to="/login">{t("Sign in")}</Link></p>
            </div>
            <div className="hero-device-card">
              <img src="/images/laptop.webp" alt={t("Premium laptop and consumer electronics arranged on a desk")} />
              <div className="hero-device-meta"><div><strong>{t("One identity. Every chapter.")}</strong><span>{t("From registration to resale and beyond.")}</span></div><div className="hero-verified">{t("HAKIO ID · ACTIVE")}</div></div>
            </div>
          </div>
        </div>
      </section>

      <section className="border-b border-line bg-white py-5">
        <div className="mx-auto grid max-w-7xl grid-cols-2 gap-5 px-5 sm:grid-cols-4 sm:px-8">
          {STEPS.map((label, i) => <div key={label} className="flex items-center gap-3"><span className="grid h-9 w-9 place-items-center rounded-xl bg-navy-50 text-xs font-extrabold text-navy-900">{String(i + 1).padStart(2, "0")}</span><span className="text-xs font-bold text-navy-900 sm:text-sm">{t(label)}</span></div>)}
        </div>
      </section>

      <section className="hakio-section mx-auto max-w-7xl px-5 sm:px-8">
        <div className="hakio-section-heading"><span className="eyebrow">{t("Why HAKIO")}</span><h2>{t("More context. Better decisions.")}</h2><p className="mt-4 max-w-2xl text-sm leading-7 text-muted">{t("A product is more than a model and a serial number. HAKIO brings product identity, available records and marketplace activity into one connected experience.")}</p></div>
        <div className="grid gap-5 md:grid-cols-3">
          {FEATURES.map((f) => <article key={f.title} className="hakio-feature-card"><img src={f.image} alt={t(f.alt)} loading="lazy" /><div className="hakio-feature-card-body"><h3>{t(f.title)}</h3><p>{t(f.body)}</p></div></article>)}
        </div>
      </section>

      <section className="hakio-trust-band py-16">
        <div className="mx-auto grid max-w-7xl gap-10 px-5 sm:px-8 lg:grid-cols-[.9fr_1.1fr] lg:items-center">
          <div><span className="hakio-eyebrow">{t("Trust by design")}</span><h2 className="mt-5 text-3xl font-extrabold tracking-tight sm:text-4xl">{t("One badge should never hide five different questions.")}</h2><p className="mt-4 max-w-xl text-sm leading-7">{t("HAKIO keeps account email, personal identity, product identity, ownership and security status distinct. A product registration or QR code alone is not proof of authenticity or ownership.")}</p><Link to="/check" className="mt-7 inline-flex rounded-xl bg-white px-5 py-3 text-sm font-extrabold text-[#0e2a24]">{t("Check a product")}</Link></div>
          <div className="rounded-2xl border border-white/15 bg-white/5 p-6" aria-labelledby="sep-h"><h3 id="sep-h" className="text-lg font-bold text-white">{t("Five things HAKIO never blurs together")}</h3><p className="mt-2 text-sm text-white/60">{t("A single \"verified\" badge hides what was actually checked. Each of these is tracked and shown on its own.")}</p><ul className="mt-6 grid gap-4 sm:grid-cols-2">{SEPARATE.map(([title, d], i) => <li key={title} className="border-l-2 border-emerald-300/50 pl-3"><p className="text-[11px] font-extrabold tracking-[.14em] text-emerald-200">{String(i + 1).padStart(2, "0")}</p><p className="mt-1 text-sm font-bold text-white">{t(title)}</p><p className="mt-1 text-xs leading-5 text-white/60">{t(d)}</p></li>)}</ul></div>
        </div>
      </section>

      <section className="hakio-section mx-auto max-w-7xl px-5 sm:px-8">
        <div className="hakio-section-heading"><span className="eyebrow">{t("One connected ecosystem")}</span><h2>{t("One platform, five connected areas")}</h2><p className="mt-3 text-sm leading-7 text-muted">{t("Every area builds on the same account and the same permanent product identity.")}</p></div>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">{AREAS.map(([title, d, to], i) => <article key={title} className="hakio-area-card"><p className="hakio-area-number">{String(i + 1).padStart(2, "0")}</p><h3 className="mt-4 font-extrabold text-navy-900">{t(title)}</h3><p className="mt-2 min-h-[78px] text-xs leading-6 text-muted">{t(d)}</p><Link to={to} className="mt-4 inline-flex items-center text-xs font-extrabold text-hakio-blue-dark underline">{t("Explore")}</Link></article>)}</div>
      </section>

      <section className="mx-auto max-w-7xl px-5 pb-20 sm:px-8">
        <div className="hakio-cta overflow-hidden rounded-3xl md:grid md:grid-cols-[1fr_.9fr]">
          <div className="p-8 sm:p-12"><span className="text-[11px] font-extrabold uppercase tracking-[.18em] text-hakio-blue-dark">{t("Start with one device")}</span><h2 className="mt-4 max-w-lg text-3xl font-extrabold tracking-tight text-navy-900 sm:text-4xl">{t("Give your device a digital identity.")}</h2><p className="mt-4 max-w-lg text-sm leading-7 text-muted">{t("Register a laptop or smartphone, create its HAKIO passport and make its product record easier to access throughout its journey.")}</p><div className="mt-7 flex flex-wrap gap-3"><Link to="/register/individual" className="rounded-xl bg-navy-900 px-5 py-3 text-sm font-extrabold text-white">{t("Create account")}</Link><Link to="/register/business" className="rounded-xl border border-line bg-white px-5 py-3 text-sm font-bold text-navy-900">{t("Register a business")}</Link></div></div>
          <img src="/images/electronics.webp" alt={t("Laptop computer photographed in a modern workspace")} className="h-64 w-full object-cover md:h-full" loading="lazy" />
        </div>
      </section>
    </>
  );
}
