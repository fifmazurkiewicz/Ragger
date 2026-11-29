export type AppNavId = "search" | "documents" | "quality" | "admin";

export const NAV_ITEMS: ReadonlyArray<{
  id: AppNavId;
  label: string;
  pathLabel: string;
}> = [
  { id: "search", label: "Szukaj", pathLabel: "/" },
  { id: "documents", label: "Dokumenty", pathLabel: "/documents" },
  { id: "quality", label: "Jakość", pathLabel: "/quality" },
  { id: "admin", label: "Admin", pathLabel: "/admin" },
];
