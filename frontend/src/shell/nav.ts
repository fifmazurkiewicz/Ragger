export type AppNavId =
  | "search"
  | "answer"
  | "searchSimply"
  | "documents"
  | "quality"
  | "laboratorium"
  | "admin"
  | "account";

export const NAV_ITEMS: ReadonlyArray<{
  id: AppNavId;
  label: string;
  pathLabel: string;
}> = [
  { id: "search", label: "Search", pathLabel: "/search" },
  { id: "answer", label: "Answer", pathLabel: "/answer" },
  { id: "searchSimply", label: "Search Simply", pathLabel: "/search-simply" },
  { id: "documents", label: "Dokumenty", pathLabel: "/documents" },
  { id: "quality", label: "Jakość", pathLabel: "/quality" },
  { id: "laboratorium", label: "Laboratorium", pathLabel: "/laboratorium" },
  { id: "admin", label: "Admin", pathLabel: "/admin" },
  { id: "account", label: "Konto", pathLabel: "/account" },
];
