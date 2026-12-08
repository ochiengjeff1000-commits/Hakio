import { Link } from "react-router-dom";
import { EmptyState } from "../components/ui";

export function NotFound({ inApp }: { inApp?: boolean }) {
  return (
    <div className="mx-auto max-w-xl px-4 py-16">
      <EmptyState title="We can't find that page" action={<Link className="font-semibold text-hakio-blue-dark underline" to={inApp ? "/app" : "/"}>{inApp ? "Back to dashboard" : "Back to home"}</Link>}>
        The link may be out of date or mistyped.
      </EmptyState>
    </div>
  );
}
