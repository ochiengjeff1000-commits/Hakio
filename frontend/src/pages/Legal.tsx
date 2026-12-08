import { Alert } from "../components/ui";

export function Legal({ kind }: { kind: "terms" | "privacy" }) {
  const title = kind === "terms" ? "Terms of Service" : "Privacy Policy";
  return (
    <div className="mx-auto max-w-2xl px-4 py-12">
      <h1 className="mb-4 text-2xl font-extrabold text-navy-900">{title}</h1>
      <Alert kind="warning" title="Placeholder text">
        Replace this page with your counsel-reviewed {title}. The version identifier recorded when users accept is set in the backend (LEGAL_VERSIONS); change it whenever the text changes materially.
      </Alert>
    </div>
  );
}
