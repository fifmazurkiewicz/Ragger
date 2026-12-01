export type AppNavId =
  "search" | "answer" | "documents" | "quality" | "admin" | "account";

export const NAV_ITEMS: ReadonlyArray<{
  id: AppNavId;
  label: string;
  pathLabel: string;
}> = [
  { id: "search", label: "Search", pathLabel: "/search" },
  { id: "answer", label: "Answer", pathLabel: "/answer" },
  { id: "documents", label: "Dokumenty", pathLabel: "/documents" },
  { id: "quality", label: "Jakość", pathLabel: "/quality" },
  { id: "admin", label: "Admin", pathLabel: "/admin" },
  { id: "account", label: "Konto", pathLabel: "/account" },
];
