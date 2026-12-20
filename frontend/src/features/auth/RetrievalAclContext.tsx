import type { AuthSession } from "./useAuthSession";
import { buildRetrievalAclContextModel } from "./retrievalAclContextModel";
import { PersistentDetails } from "../../components/ui/PersistentDetails";
import { DETAILS_STORAGE_KEYS } from "../../components/ui/detailsStorage";

/** Kontekst ACL sesji dla `/v1/search` i `/v1/answer` (FAZA 2, AUTH-05). */
export function RetrievalAclContext({
  auth,
}: {
  auth: Pick<AuthSession, "status" | "user">;
}) {
  const model = buildRetrievalAclContextModel(auth.status, auth.user);

  if (model.kind === "checking") {
    return (
      <p
        className="mt-3 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-600"
        role="status"
      >
        Sprawdzanie kontekstu ACL…
      </p>
    );
  }

  if (model.kind === "unavailable") {
    return (
      <p
        className="mt-3 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-950"
        role="status"
      >
        Kontekst sesji niedostępny — backend może odrzucić search/answer bez
        logowania.
      </p>
    );
  }

  if (model.kind === "anonymous") {
    return (
      <PersistentDetails
        storageKey={DETAILS_STORAGE_KEYS.acl}
        className="mt-3 rounded-lg border border-slate-200 bg-slate-50 px-3 py-1 text-sm text-slate-700"
        summary={
          <span role="status">
            <span className="font-medium text-slate-900">Niezalogowany</span>
            <span className="text-slate-600">
              {" "}
              · bez filtra ACL katalogu/grup
            </span>
          </span>
        }
      >
        <p>
          Bez sesji użytkownika nie ma filtra „mój katalog + moje grupy”.
          Zaloguj się w zakładce Konto albo użyj klucza API (Bearer), jeśli
          backend wymaga uwierzytelnienia.
        </p>
      </PersistentDetails>
    );
  }

  if (model.fullAccess) {
    return (
      <p
        className="mt-3 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-700"
        role="status"
      >
        <span className="font-medium text-slate-900">Administrator</span>
        <span className="text-slate-600"> · pełny dostęp</span>
      </p>
    );
  }

  const scopeParts = ["Twój prywatny katalog"];
  if (model.groupNames.length > 0) {
    scopeParts.push(
      model.groupNames.length === 1
        ? `grupa „${model.groupNames[0]}”`
        : `grupy: ${model.groupNames.join(", ")}`,
    );
  }

  const adminHint =
    model.role === "admin"
      ? " Rola admin nie rozszerza automatycznie retrieval — obowiązuje członkostwo jak przy zwykłym użytkowniku."
      : "";

  const oneLine = (
    <>
      Szukasz jako{" "}
      <span className="font-medium text-slate-900">{model.login}</span>
      {model.role === "admin" ? (
        <span className="ml-1 rounded bg-slate-200 px-1.5 py-0.5 text-xs font-medium text-slate-800">
          admin
        </span>
      ) : null}
      <span className="text-slate-600"> · {scopeParts.join(" + ")}</span>
    </>
  );

  return (
    <PersistentDetails
      storageKey={DETAILS_STORAGE_KEYS.acl}
      className="mt-3 rounded-lg border border-slate-200 bg-slate-50/90 px-3 py-1 text-sm text-slate-700"
      summary={<span aria-label="Kontekst ACL wyszukiwania">{oneLine}</span>}
    >
      <p>
        Widoczne dokumenty:{" "}
        <span className="text-slate-900">{scopeParts.join(" + ")}</span>
        {model.groupNames.length === 0 ? (
          <span className="text-slate-600">
            {" "}
            (brak grup — tylko prywatny katalog)
          </span>
        ) : null}
        .
      </p>
      <p className="mt-1 text-xs text-slate-600">
        Filtr ACL stosuje serwer w Qdrant na każdym zapytaniu search/answer.
        {adminHint}
      </p>
    </PersistentDetails>
  );
}
