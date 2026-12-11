import { useT, tr } from "../i18n";
import { Link } from "react-router-dom";
import { EmptyState } from "../components/ui";

export function NotFound({ inApp }: { inApp?: boolean }) { const t = useT();
  return (
    <div className="mx-auto max-w-xl px-4 py-16">
      <EmptyState title={t("We can't find that page")} action={<Link className="font-semibold text-hakio-blue-dark underline" to={inApp ? "/app" : "/"}>{inApp ? tr("Back to dashboard") : tr("Back to home")}</Link>}>
        {t("The link may be out of date or mistyped.")}
      </EmptyState>
    </div>
  );
}
