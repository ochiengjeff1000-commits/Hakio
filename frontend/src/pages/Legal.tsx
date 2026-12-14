import { useT } from "../i18n";
type LegalKind = "terms" | "privacy";

type LegalSection = {
  heading: string;
  paragraphs?: string[];
  bullets?: string[];
};

const termsSections: LegalSection[] = [
  {
    heading: "1. About HAKIO",
    paragraphs: [
      "HAKIO is a product identity and provenance platform. Depending on the features made available to you, the platform may allow you to register products, maintain product records, review information associated with a product, record or request an ownership transfer, and publish or respond to product listings.",
      "HAKIO is a record-keeping and information service. Unless a feature expressly says otherwise, HAKIO is not the manufacturer, seller, importer, distributor, insurer, repairer, payment provider, or legal owner of a product listed or recorded on the platform."
    ]
  },
  {
    heading: "2. Acceptance and eligibility",
    paragraphs: [
      "By creating an account, accessing, or using HAKIO, you agree to these Terms. If you do not agree, do not create an account or use the platform.",
      "You must provide accurate information and be legally capable of entering into these Terms. If you use HAKIO on behalf of a business or another organisation, you confirm that you are authorised to bind that organisation. HAKIO is not intended for children under 18. A parent or legal guardian should not create an account for a child without first contacting HAKIO."
    ]
  },
  {
    heading: "3. Accounts and account security",
    bullets: [
      "Keep your login credentials and verification codes confidential. You are responsible for activity carried out through your account, except to the extent caused by HAKIO's failure to meet its legal obligations.",
      "Provide current, truthful contact and account information and update it when it changes.",
      "Do not impersonate another person, create an account using information you are not authorised to use, or attempt to access another user's account.",
      "Tell HAKIO promptly if you suspect unauthorised access or a security incident involving your account.",
      "HAKIO may request reasonable information to verify an account or investigate suspected misuse."
    ]
  },
  {
    heading: "4. Product registration and identity records",
    paragraphs: [
      "You may submit product details such as a product category, make, model, serial number, photographs, purchase information, and other information requested by the relevant feature. You confirm that you have the right to submit that information and that it is accurate to the best of your knowledge.",
      "A HAKIO record, identifier, status, or verification result is based on information and checks available to HAKIO at the relevant time. It is not, by itself, proof that a product is genuine, safe, unused, not stolen, free of liens, or legally owned by the person presenting it. Serial numbers and other identifiers can be copied, altered, mistyped, or misused.",
      "You should independently inspect a product, request original purchase evidence where appropriate, and use relevant manufacturer, law-enforcement, registry, or professional channels before relying on a product record for a significant transaction."
    ]
  },
  {
    heading: "5. Ownership records and transfers",
    paragraphs: [
      "Where available, HAKIO may allow users to record a claimed ownership relationship or initiate an ownership transfer. A platform record reflects information submitted and the workflow completed on HAKIO; it does not itself create, determine, or conclusively establish legal title.",
      "Only initiate a transfer if you are authorised to do so. Review the product and recipient details carefully before confirming. A recipient should independently check the product and the transfer request before accepting it.",
      "HAKIO may place a transfer on hold, request supporting information, decline a request, or refer a disputed record for review where fraud, error, conflicting claims, or legal restrictions are suspected."
    ]
  },
  {
    heading: "6. Listings, sales and transactions",
    paragraphs: [
      "If marketplace or listing features are available, users are responsible for the accuracy and legality of their listings, communications, offers, and transactions. A listing on HAKIO is not an endorsement, guarantee, or certification by HAKIO.",
      "Unless a specific feature expressly states that HAKIO is processing a payment, HAKIO is not a party to the sale and does not receive, hold, or guarantee the purchase price. Buyers and sellers are responsible for agreeing on payment, delivery, inspection, returns, warranties, taxes, and any other transaction terms.",
      "Do not use HAKIO to list goods you do not have authority to sell, stolen or counterfeit goods, prohibited items, or goods whose sale is unlawful. Do not misrepresent a product's condition, history, identity, ownership, or availability."
    ]
  },
  {
    heading: "7. Acceptable use",
    bullets: [
      "Do not submit false, misleading, stolen, unlawfully obtained, or unauthorised information.",
      "Do not use HAKIO to facilitate fraud, theft, trafficking in stolen goods, harassment, discrimination, or any unlawful activity.",
      "Do not probe, scan, disrupt, overload, reverse engineer, or attempt to bypass platform security or access controls, except where applicable law permits this and the activity does not compromise HAKIO or other users.",
      "Do not upload malware, malicious code, or content that infringes another person's rights.",
      "Do not scrape, harvest, resell, or misuse platform data or another user's personal information.",
      "Do not interfere with another user's access to or use of HAKIO."
    ]
  },
  {
    heading: "8. User content and permission to operate the service",
    paragraphs: [
      "You retain any rights you hold in content you submit. You grant HAKIO a non-exclusive, worldwide, royalty-free permission to host, store, reproduce, process, display, and use that content only as reasonably necessary to provide, secure, maintain, and improve the services, handle support requests, and meet legal obligations.",
      "You confirm that you have the rights and permissions needed to submit the content and grant this permission. You should not upload information or images that you are not authorised to share."
    ]
  },
  {
    heading: "9. Intellectual property",
    paragraphs: [
      "HAKIO and its licensors retain rights in the platform, software, design, branding, documentation, and related materials, excluding user content and third-party materials. These Terms give you a limited, personal, revocable, non-transferable right to use HAKIO for its intended purposes. No other rights are transferred to you."
    ]
  },
  {
    heading: "10. Third-party services",
    paragraphs: [
      "Some features may rely on third-party hosting, communications, analytics, identity, payment, or other service providers, or may link to third-party websites. Those services may have their own terms and privacy notices. HAKIO is not responsible for third-party services to the extent permitted by law, and their availability may affect HAKIO features."
    ]
  },
  {
    heading: "11. Availability, changes and suspension",
    paragraphs: [
      "HAKIO may add, change, suspend, or discontinue features to maintain or improve the service, address security or operational issues, or comply with law. We aim to keep the platform available but do not promise uninterrupted or error-free operation.",
      "We may restrict or suspend access where reasonably necessary to protect users, investigate suspected misuse, enforce these Terms, address a security risk, or comply with law. Where appropriate and lawful, we will provide notice and an opportunity to resolve the issue."
    ]
  },
  {
    heading: "12. Disclaimers",
    paragraphs: [
      "To the maximum extent permitted by applicable law, HAKIO is provided on an “as available” basis. We do not warrant that every product record, user statement, identifier, listing, or verification result is complete, current, accurate, authentic, or independently confirmed.",
      "HAKIO does not guarantee product authenticity, safety, provenance, non-theft, legal ownership, seller reliability, buyer payment, or completion of a transaction. You are responsible for making your own checks and decisions."
    ]
  },
  {
    heading: "13. Liability",
    paragraphs: [
      "Nothing in these Terms excludes or limits liability that cannot lawfully be excluded or limited, including liability for fraud or for death or personal injury caused by negligence where such limitation is prohibited.",
      "To the maximum extent permitted by law, HAKIO will not be liable for indirect, incidental, special, consequential, or punitive loss, or for loss of profits, business, opportunity, goodwill, or data arising from use of the platform. To the extent liability may lawfully be limited, HAKIO's aggregate liability for claims relating to the service will be limited to the amount, if any, you paid directly to HAKIO for the relevant service in the 12 months before the event giving rise to the claim. This limit does not apply where prohibited by law."
    ]
  },
  {
    heading: "14. Indemnity",
    paragraphs: [
      "To the extent permitted by law, you are responsible for losses, claims, and reasonable costs arising from your unlawful use of HAKIO, your material breach of these Terms, or content you submit that infringes another person's rights. This clause does not apply to the extent a claim was caused by HAKIO's own breach of law or legal obligations."
    ]
  },
  {
    heading: "15. Privacy",
    paragraphs: [
      "Our Privacy Policy explains how HAKIO collects, uses, stores, and shares personal data. By using HAKIO, you acknowledge that your personal data will be handled as described in that policy and in accordance with applicable data protection law."
    ]
  },
  {
    heading: "16. Governing law and disputes",
    paragraphs: [
      "These Terms are governed by the laws of Kenya, unless mandatory consumer protection or other applicable law requires otherwise. The parties should first try to resolve a dispute in good faith by contacting HAKIO. If it cannot be resolved, it may be referred to the competent courts of Kenya, subject to any mandatory rights or procedures available to a user in another jurisdiction."
    ]
  },
  {
    heading: "17. Changes to these Terms",
    paragraphs: [
      "We may update these Terms to reflect changes to HAKIO, our practices, or applicable law. We will update the effective date or version shown on this page. Where a change is material, we will take reasonable steps to notify users and, where required, obtain renewed acceptance. Continued use after an updated version takes effect means you accept the updated Terms, to the extent permitted by law."
    ]
  },
  {
    heading: "18. Contact",
    paragraphs: [
      "For questions, complaints, or notices about these Terms, contact: ochiengjeff1000@gmail.com."
    ]
  }
];

const privacySections: LegalSection[] = [
  {
    heading: "1. Who is responsible for your data",
    paragraphs: [
      "This Privacy Policy explains how HAKIO handles personal data when you visit or use the HAKIO platform. In this policy, “HAKIO”, “we”, “us”, or “our” refers to the HAKIO platform and the team operating it."
    ]
  },
  {
    heading: "2. Personal data we may collect",
    bullets: [
      "Account and contact information, such as your name, email address, account credentials or authentication data, and account preferences.",
      "Product information you submit, such as product category, make, model, serial number, photographs, purchase evidence, product descriptions, and related identifiers.",
      "Ownership and transaction workflow information, such as transfer requests, claimed ownership history, listing details, messages or support records, and actions taken in the platform.",
      "Verification and security information, such as verification outcomes, device and browser information, IP address, log data, fraud-prevention signals, and records of account or platform activity.",
      "Communications you send to us, including support requests, feedback, and reports.",
      "Technical and usage information collected through cookies or similar technologies, where used, such as session data and interactions with platform pages."
    ]
  },
  {
    heading: "3. How we obtain personal data",
    paragraphs: [
      "We collect information directly from you when you create an account, register a product, submit a transfer or listing, contact support, or otherwise use HAKIO. We may also generate technical, security, and activity records when you use the platform.",
      "Where a feature requires it, we may receive information from another user involved in a product or ownership workflow, or from service providers that help us operate, secure, or verify aspects of the service. We will handle such information in accordance with applicable law."
    ]
  },
  {
    heading: "4. Why we use personal data",
    bullets: [
      "To create and manage accounts, authenticate users, and provide access to HAKIO.",
      "To create and maintain product records, display submitted information, and support ownership-record or transfer workflows.",
      "To operate listings and marketplace-related features where available.",
      "To communicate with you, respond to support requests, and send important service or security notices.",
      "To protect users and HAKIO, detect and investigate fraud or misuse, enforce our terms, and maintain platform security.",
      "To maintain, troubleshoot, analyse, and improve platform performance and reliability.",
      "To comply with legal obligations and establish, exercise, or defend legal claims."
    ]
  },
  {
    heading: "5. Legal grounds for processing",
    paragraphs: [
      "Where required by applicable data protection law, we rely on one or more lawful grounds for processing, including performing a contract with you or taking steps at your request before entering into a contract; complying with legal obligations; pursuing legitimate interests such as securing and improving HAKIO, preventing fraud, and supporting product records, where those interests are not overridden by your rights; and your consent where consent is required or is the appropriate legal basis.",
      "Where we rely on consent, you may withdraw it. Withdrawal does not affect processing that took place before withdrawal or processing based on another lawful ground."
    ]
  },
  {
    heading: "6. When we share personal data",
    paragraphs: [
      "We do not sell your personal data. We may share relevant information with service providers that support hosting, database operations, email delivery, security, analytics, customer support, and other platform functions. When authorised staff use AI-assisted evidence review, submitted purchase or ownership documents may be processed by an AI service provider to extract visible identifiers and document details. This is only a review aid; HAKIO staff make verification decisions. Providers may process information only as needed to provide services to us and subject to appropriate safeguards.",
      "Where you use a product, transfer, or listing feature, information you submit may be shown to other users to the extent necessary for that feature. Consider carefully what you choose to make visible.",
      "We may disclose information to regulators, law-enforcement agencies, courts, or other parties where required by law or where reasonably necessary to protect rights, safety, property, users, or the platform. We may also disclose information in connection with a business restructuring or transfer, subject to applicable law and appropriate safeguards."
    ]
  },
  {
    heading: "7. International transfers",
    paragraphs: [
      "Some of our service providers or infrastructure may be located outside Kenya, and your personal data may therefore be processed in other countries. Where personal data is transferred internationally, we will take steps required by applicable law to ensure an appropriate level of protection, such as relying on an adequacy decision where available or putting appropriate contractual or other safeguards in place."
    ]
  },
  {
    heading: "8. How long we keep personal data",
    paragraphs: [
      "We keep personal data only for as long as reasonably necessary for the purposes described in this policy, including providing the service, maintaining product and account records, resolving disputes, preventing fraud, enforcing agreements, and meeting legal, accounting, or reporting obligations.",
      "Retention periods depend on the type of information and why it is held. When information is no longer required, we will delete it, anonymise it, or securely dispose of it, unless the law requires or permits longer retention. We apply retention periods appropriate to the type of information and the purposes for which it is held."
    ]
  },
  {
    heading: "9. Security",
    paragraphs: [
      "We use reasonable technical and organisational measures designed to protect personal data against unauthorised access, loss, misuse, alteration, or disclosure. No online service or method of storage is completely secure. You should protect your credentials and notify us promptly if you suspect your account has been compromised."
    ]
  },
  {
    heading: "10. Your data protection rights",
    paragraphs: [
      "Subject to applicable law and any lawful limitations, you may have rights to be informed about the processing of your personal data, access it, request correction of inaccurate or misleading data, request deletion, object to or request restriction of certain processing, withdraw consent where processing is based on consent, and request portability where applicable. You may also have the right to raise a complaint with the relevant data protection regulator.",
      "To exercise a right, contact us using the contact details provided in the Contact and complaints section. We may need to verify your identity and clarify your request. We will respond within the time required by applicable law. A request to delete information may be limited where we have a lawful reason or obligation to retain it."
    ]
  },
  {
    heading: "11. Cookies and similar technologies",
    paragraphs: [
      "HAKIO may use essential cookies or similar technologies to maintain sessions, support account security, remember preferences, and operate the platform. If we use analytics or advertising technologies that require consent, we will provide appropriate information and controls. You can also manage cookies through your browser, although disabling essential cookies may affect platform functionality."
    ]
  },
  {
    heading: "12. Children",
    paragraphs: [
      "HAKIO is not intended for children under 18, and we do not knowingly invite children to create accounts or submit personal data. If you believe a child has provided personal data to HAKIO, contact us using the contact details provided in the Contact and complaints section so we can assess and take appropriate action."
    ]
  },
  {
    heading: "13. Third-party websites and services",
    paragraphs: [
      "HAKIO may contain links to third-party websites or integrate third-party services. Their privacy practices are governed by their own policies, not this one. Review those policies before providing personal data to them."
    ]
  },
  {
    heading: "14. Personal data breaches",
    paragraphs: [
      "If we become aware of a personal data breach, we will assess and respond to it and make notifications to affected individuals and relevant authorities where and when required by applicable law."
    ]
  },
  {
    heading: "15. Changes to this Privacy Policy",
    paragraphs: [
      "We may update this policy as HAKIO and applicable law change. We will publish the updated version on this page and revise the effective date or version. If a change materially affects how we process personal data, we will take reasonable steps to notify users and obtain consent where legally required."
    ]
  },
  {
    heading: "16. Contact and complaints",
    paragraphs: [
      "For privacy questions or to exercise your data protection rights, contact: ochiengjeff1000@gmail.com.",
      "If you are not satisfied with our response, you may have the right to lodge a complaint with the Office of the Data Protection Commissioner in Kenya or another competent supervisory authority, as applicable."
    ]
  }
];

export function Legal({ kind }: { kind: LegalKind }) { const t = useT();
  const isTerms = kind === "terms";
  const title = isTerms ? "Terms of Service" : "Privacy Policy";
  const sections = isTerms ? termsSections : privacySections;
  const effectiveDate = "10 December 2026";

  return (
    <main className="mx-auto w-full max-w-4xl px-4 py-10 sm:px-6 sm:py-14">
      <header className="mb-8 border-b border-gray-200 pb-6">
        <p className="mb-2 text-sm font-semibold uppercase tracking-wider text-emerald-700">
          {t("HAKIO Legal")}
        </p>
        <h1 className="text-3xl font-extrabold tracking-tight text-navy-900 sm:text-4xl">
          {title}
        </h1>
        <p className="mt-3 text-sm text-gray-500">
          {t("Effective date:")} {effectiveDate}
        </p>
      </header>

      <div className="space-y-8 text-[15px] leading-7 text-gray-700">
        {sections.map((section) => (
          <section key={section.heading}>
            <h2 className="mb-3 text-lg font-bold text-navy-900">
              {section.heading}
            </h2>
            {section.paragraphs?.map((paragraph, index) => (
              <p className="mb-3 last:mb-0" key={index}>
                {paragraph}
              </p>
            ))}
            {section.bullets && (
              <ul className="ml-5 list-disc space-y-2">
                {section.bullets.map((bullet, index) => (
                  <li key={index}>{bullet}</li>
                ))}
              </ul>
            )}
          </section>
        ))}
      </div>

      <footer className="mt-12 border-t border-gray-200 pt-5 text-sm text-gray-500">
        {t("HAKIO ·")} {title}
      </footer>
    </main>
  );
}
