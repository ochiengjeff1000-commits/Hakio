import { Link } from "react-router-dom";
import { Icon } from "../components/Icons";
import { tt, useT } from "../i18n";

const SEPARATE = [
  [tt("Account email"), tt("Your contact address is confirmed by a code we email you.")],
  [tt("Identity"), tt("Who you are as a person. Collected only when a transaction or rule requires it.")],
  [tt("Product identity"), tt("Which physical device a HAKIO record refers to.")],
  [tt("Ownership"), tt("Who holds a device. Registering a product is not proof of owning it.")],
  [tt("Security status"), tt("Clear, lost, stolen or disputed. Reports are reviewed before they count as fact.")],
];
const AREAS = [
  [tt("HAKIO Identity"), tt("Register laptops and phones, get a permanent HAKIO ID, a digital passport and a QR code."), "/app/products/new",],
  [tt("HAKIO Trust"), tt("Duplicate-identifier checks, lost and stolen reports, reviews and appeals."), "/check"],
  [tt("HAKIO Lifecycle"), tt("Supply-chain facts from verified organizations, repairs, warranty and ownership history."), "/check"],
  [tt("HAKIO Marketplace"), tt("Buy and sell with every listing tied to its product's identity and security status."), "/marketplace"],
  [tt("HAKIO Commerce"), tt("Business plans paid by M-Pesa or card where the operator has enabled a provider."), "/app/billing"],
];
const FEATURES = [
  { title: "A digital identity for every device", body: "Give a laptop or smartphone a persistent HAKIO ID, separate from its manufacturer serial number or IMEI.", image: "https://images.unsplash.com/photo-1496181133206-80ce9b88a853?auto=format&fit=crop&w=1000&q=85", alt: "Laptop on a clean desk" },
  { title: "A clearer picture before you buy", body: "Review available product details, separate verification statuses and recorded lifecycle events before making a decision.", image: "https://images.unsplash.com/photo-1511707171634-5f897ff02aa9?auto=format&fit=crop&w=1000&q=85", alt: "Smartphone product close-up" },
  { title: "A record that can move with the product", body: "Keep a product's identity while ownership changes and eligible repairs or other lifecycle events are recorded.", image: "https://images.unsplash.com/photo-1581091226825-a6a2a5aee158?auto=format&fit=crop&w=1000&q=85", alt: "Technician working with electronics" },
];

export default function Landing() {
  const t = useT();
  return (
    <>
      <section className="hakio-hero">
        <div className="mx-auto max-w-7xl px-5 sm:px-8">
          <div className="hakio-hero-inner">
            <div className="relative z-10">
              <span className="hakio-eyebrow">Product identity · Trust · Lifecycle</span>
              <h1 className="mt-6">Every product has a story. <em>Make yours verifiable.</em></h1>
              <p className="mt-6 max-w-xl text-base leading-8 sm:text-lg">{t("HAKIO gives laptops and smartphones a lasting identity, so buyers, owners and businesses can check a device's story before they trust it.")}</p>
              <div className="mt-8 flex flex-wrap gap-3">
                <Link to="/register/individual" className="hero-primary">{t("Create a personal account")} <span className="ml-2"></span></Link>
                <Link to="/marketplace" className="hero-secondary">Explore marketplace</Link>
              </div>
              <div className="mt-6 flex flex-wrap gap-x-6 gap-y-2 text-xs font-semibold text-white/65">
                <span> Persistent product identity</span><span> QR-enabled passport</span><span> Ownership history</span>
              </div>
              <p className="mt-5 text-sm text-white/65">{t("Already registered?")} <Link className="font-bold text-emerald-200 underline" to="/login">{t("Sign in")}</Link></p>
            </div>
            <div className="hero-device-card">
              <img src="https://images.unsplash.com/photo-1498049794561-7780e7231661?auto=format&fit=crop&w=1100&q=88" alt="Premium laptop and consumer electronics arranged on a desk" />
              <div className="hero-device-meta"><div><strong>One identity. Every chapter.</strong><span>From registration to resale and beyond.</span></div><div className="hero-verified">HAKIO ID · ACTIVE</div></div>
            </div>
          </div>
        </div>
      </section>

      <section className="border-b border-line bg-white py-5">
        <div className="mx-auto grid max-w-7xl grid-cols-2 gap-5 px-5 sm:grid-cols-4 sm:px-8">
          {[ ["01", "Register a product"], ["02", "Create its passport"], ["03", "Record its journey"], ["04", "Transfer with care"] ].map(([n, label]) => <div key={n} className="flex items-center gap-3"><span className="grid h-9 w-9 place-items-center rounded-xl bg-navy-50 text-xs font-extrabold text-navy-900">{n}</span><span className="text-xs font-bold text-navy-900 sm:text-sm">{label}</span></div>)}
        </div>
      </section>

      <section className="hakio-section mx-auto max-w-7xl px-5 sm:px-8">
        <div className="hakio-section-heading"><span className="eyebrow">Why HAKIO</span><h2>More context. Better decisions.</h2><p className="mt-4 max-w-2xl text-sm leading-7 text-muted">A product is more than a model and a serial number. HAKIO brings product identity, available records and marketplace activity into one connected experience.</p></div>
        <div className="grid gap-5 md:grid-cols-3">
          {FEATURES.map((f) => <article key={f.title} className="hakio-feature-card"><img src={f.image} alt={f.alt} loading="lazy"/><div className="hakio-feature-card-body"><h3>{f.title}</h3><p>{f.body}</p></div></article>)}
        </div>
      </section>

      <section className="hakio-trust-band py-16">
        <div className="mx-auto grid max-w-7xl gap-10 px-5 sm:px-8 lg:grid-cols-[.9fr_1.1fr] lg:items-center">
          <div><span className="hakio-eyebrow">Trust by design</span><h2 className="mt-5 text-3xl font-extrabold tracking-tight sm:text-4xl">One badge should never hide five different questions.</h2><p className="mt-4 max-w-xl text-sm leading-7">HAKIO keeps account email, personal identity, product identity, ownership and security status distinct. A product registration or QR code alone is not proof of authenticity or ownership.</p><Link to="/check" className="mt-7 inline-flex rounded-xl bg-white px-5 py-3 text-sm font-extrabold text-navy-900">{t("Check a product")} <span className="ml-2"></span></Link></div>
          <div className="rounded-2xl border border-white/15 bg-white/5 p-6 backdrop-blur-sm" aria-labelledby="sep-h"><h3 id="sep-h" className="text-lg font-bold text-white">{t("Five things HAKIO never blurs together")}</h3><p className="mt-2 text-sm text-white/60">{t("A single \"verified\" badge hides what was actually checked. Each of these is tracked and shown on its own.")}</p><ul className="mt-6 grid gap-4 sm:grid-cols-2">{SEPARATE.map(([title, d]) => <li key={title} className="flex gap-3"><span className="mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-full bg-emerald-300/15 text-emerald-200"><Icon name="check" className="h-3.5 w-3.5"/></span><div><p className="text-sm font-bold text-white">{t(title)}</p><p className="mt-1 text-xs leading-5 text-white/60">{t(d)}</p></div></li>)}</ul></div>
        </div>
      </section>

      <section className="hakio-section mx-auto max-w-7xl px-5 sm:px-8">
        <div className="hakio-section-heading"><span className="eyebrow">One connected ecosystem</span><h2>{t("One platform, five connected areas")}</h2><p className="mt-3 text-sm leading-7 text-muted">{t("Every area builds on the same account and the same permanent product identity.")}</p></div>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">{AREAS.map(([title, d, to, symbol]) => <article key={title} className="hakio-area-card"><div className="hakio-area-icon">{symbol}</div><h3 className="mt-5 font-extrabold text-navy-900">{t(title)}</h3><p className="mt-2 min-h-[78px] text-xs leading-6 text-muted">{t(d)}</p><Link to={to} className="mt-4 inline-flex items-center text-xs font-extrabold text-hakio-blue-dark">{t("Explore")} <span className="ml-2"></span></Link></article>)}</div>
      </section>

      <section className="mx-auto max-w-7xl px-5 pb-20 sm:px-8">
        <div className="overflow-hidden rounded-3xl bg-[#f0eadf] md:grid md:grid-cols-[1fr_.9fr]">
          <div className="p-8 sm:p-12"><span className="text-[11px] font-extrabold uppercase tracking-[.18em] text-[#087d5b]">Start with one device</span><h2 className="mt-4 max-w-lg text-3xl font-extrabold tracking-tight text-navy-900 sm:text-4xl">Give your device a digital identity.</h2><p className="mt-4 max-w-lg text-sm leading-7 text-muted">Register a laptop or smartphone, create its HAKIO passport and make its product record easier to access throughout its journey.</p><div className="mt-7 flex flex-wrap gap-3"><Link to="/register/individual" className="rounded-xl bg-navy-900 px-5 py-3 text-sm font-extrabold text-white">Create account</Link><Link to="/register/business" className="rounded-xl border border-navy-900/15 bg-white/70 px-5 py-3 text-sm font-bold text-navy-900">Register a business</Link></div></div>
          <img src="https://images.unsplash.com/photo-1517336714731-489689fd1ca8?auto=format&fit=crop&w=1200&q=85" alt="Laptop computer photographed in a modern workspace" className="h-64 w-full object-cover md:h-full" loading="lazy"/>
        </div>
      </section>
    </>
  );
}
