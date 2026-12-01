import type { ReactNode } from "react";
import { NAV_ITEMS, type AppNavId } from "./nav";
import { LocalModeBanner } from "./LocalModeBanner";
import { ServiceStatusBar } from "./ServiceStatusBar";

export function AppShell({
  activeNav,
  onNavigate,
  children,
  backendHealth,
  qdrantHealth,
  searchMockBanner,
  envMockEnabled,
  mockDataBanner,
  userBar,
}: {
  activeNav: AppNavId;
  onNavigate: (id: AppNavId) => void;
  children: ReactNode;
  backendHealth: "loading" | "ok" | "down";
  qdrantHealth: "loading" | "ok" | "down" | "skipped";
  searchMockBanner: boolean;
  envMockEnabled: boolean;
  mockDataBanner: boolean;
  userBar?: ReactNode;
}) {
  const backendOk = backendHealth === "loading" ? null : backendHealth === "ok";

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      {mockDataBanner ? (
        <div
          role="status"
          className="border-b border-amber-200 bg-amber-50 px-4 py-2 text-center text-sm text-amber-900"
        >
          Dane przykładowe (mock) — wyniki wyszukiwania nie pochodzą z backendu.
        </div>
      ) : null}
      <LocalModeBanner backendOk={backendOk} />
      <ServiceStatusBar
        backendHealth={backendHealth}
        qdrantHealth={qdrantHealth}
        mockActive={searchMockBanner}
        envMockEnabled={envMockEnabled}
      />
      <div className="mx-auto flex max-w-7xl gap-0 lg:gap-6">
        <nav
          aria-label="Główna nawigacja"
          className="w-full shrink-0 border-b border-slate-200 bg-white lg:w-56 lg:border-b-0 lg:border-r lg:min-h-[calc(100vh-8rem)]"
        >
          <div className="px-4 py-4 lg:sticky lg:top-0">
            <p className="text-xs font-medium tracking-wide text-slate-500 uppercase">
              Ragger
            </p>
            <p className="mt-1 text-sm text-slate-600">UI-14 · UI-16 · R1</p>
            <ul className="mt-4 flex gap-1 overflow-x-auto lg:flex-col lg:gap-1">
              {NAV_ITEMS.map((item) => {
                const active = item.id === activeNav;
                return (
                  <li key={item.id} className="shrink-0">
                    <button
                      type="button"
                      onClick={() => onNavigate(item.id)}
                      aria-current={active ? "page" : undefined}
                      aria-label={`Sekcja ${item.label}`}
                      className={`min-h-11 w-full rounded-lg px-3 py-2 text-left text-sm font-medium focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-slate-600 ${
                        active
                          ? "bg-slate-900 text-white"
                          : "text-slate-700 hover:bg-slate-100"
                      }`}
                    >
                      {item.label}
                    </button>
                  </li>
                );
              })}
            </ul>
            {userBar}
          </div>
        </nav>
        <main className="min-w-0 flex-1 px-4 py-6 sm:px-6">{children}</main>
      </div>
    </div>
  );
}
