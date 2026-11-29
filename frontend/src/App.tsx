import { DocumentChunksFeature } from "./features/documents/DocumentChunksFeature";
import { IngestFeature } from "./features/ingest/IngestFeature";
import { SearchFeature } from "./features/search/SearchFeature";
import { useRaggerWorkspace } from "./features/useRaggerWorkspace";
import { AppShell } from "./shell/AppShell";
import { PlaceholderPage } from "./shell/PlaceholderPage";

export default function App() {
  const ws = useRaggerWorkspace();

  const workspaceGrid = (
    <div className="grid gap-6 lg:grid-cols-2">
      <IngestFeature
        uploadBusy={ws.uploadBusy}
        uploadError={ws.uploadError}
        uploadRows={ws.uploadRows}
        activeDocId={ws.activeDocId}
        onUpload={(files) => void ws.onUpload(files)}
        onSelectDocument={ws.selectDocument}
      />
      <SearchFeature
        query={ws.query}
        onQueryChange={ws.setQuery}
        onSearch={() => void ws.onSearch()}
        searchBusy={ws.searchBusy}
        searchError={ws.searchError}
        searchMockBanner={ws.searchMockBanner}
        searchTitleSuffix={ws.searchTitleSuffix}
        activeDocFilename={ws.activeDocFilename}
        activeDocCompleted={ws.activeDocCompleted}
        searchScopeDocOnly={ws.searchScopeDocOnly}
        onSearchScopeDocOnlyChange={ws.setSearchScopeDocOnly}
        diagnosticMode={ws.diagnosticMode}
        onDiagnosticModeChange={ws.onDiagnosticModeChange}
        searchResultsAnnounced={ws.searchResultsAnnounced}
        searchStages={ws.searchStages}
        searchTimingsMs={ws.searchTimingsMs}
        searchDegraded={ws.searchDegraded}
        searchDrexRejected={ws.searchDrexRejected}
        searchFunnelExpanded={ws.searchFunnelExpanded}
        onToggleFunnelExpanded={() => ws.setSearchFunnelExpanded((v) => !v)}
        traceId={ws.traceId}
        searchAbstain={ws.searchAbstain}
        searchAbstainMessage={ws.searchAbstainMessage}
        fragments={ws.fragments}
      />
      <DocumentChunksFeature
        activeDocId={ws.activeDocId}
        activeDocCompleted={ws.activeDocCompleted}
        activeJobStatus={ws.activeDocRow?.job}
        chunks={ws.chunks}
        chunksLoading={ws.chunksLoading}
        chunksError={ws.chunksError}
        chunksPendingIngest={ws.chunksPendingIngest}
        chunksNextOffset={ws.chunksNextOffset}
        onLoadMore={() =>
          ws.activeDocId &&
          ws.chunksNextOffset != null &&
          void ws.loadChunks(ws.activeDocId, ws.chunksNextOffset, true)
        }
      />
    </div>
  );

  let main: React.ReactNode;
  switch (ws.activeNav) {
    case "documents":
      main = (
        <div className="grid gap-6">
          <IngestFeature
            uploadBusy={ws.uploadBusy}
            uploadError={ws.uploadError}
            uploadRows={ws.uploadRows}
            activeDocId={ws.activeDocId}
            onUpload={(files) => void ws.onUpload(files)}
            onSelectDocument={ws.selectDocument}
          />
          <DocumentChunksFeature
            activeDocId={ws.activeDocId}
            activeDocCompleted={ws.activeDocCompleted}
            activeJobStatus={ws.activeDocRow?.job}
            chunks={ws.chunks}
            chunksLoading={ws.chunksLoading}
            chunksError={ws.chunksError}
            chunksPendingIngest={ws.chunksPendingIngest}
            chunksNextOffset={ws.chunksNextOffset}
            onLoadMore={() =>
              ws.activeDocId &&
              ws.chunksNextOffset != null &&
              void ws.loadChunks(ws.activeDocId, ws.chunksNextOffset, true)
            }
          />
        </div>
      );
      break;
    case "quality":
      main = <PlaceholderPage nav="quality" />;
      break;
    case "admin":
      main = <PlaceholderPage nav="admin" />;
      break;
    case "search":
    default:
      main = (
        <>
          <header className="mb-6 border-b border-slate-200 pb-4">
            <h1 className="text-2xl font-semibold tracking-tight">
              Playground · ingest na API · {ws.searchTitleSuffix}
            </h1>
          </header>
          {workspaceGrid}
        </>
      );
  }

  return (
    <AppShell
      activeNav={ws.activeNav}
      onNavigate={ws.setActiveNav}
      backendHealth={ws.backendHealth}
      qdrantHealth={ws.qdrantHealth}
      searchMockBanner={ws.searchMockBanner}
      envMockEnabled={ws.envMockEnabled}
      mockDataBanner={ws.searchMockBanner}
    >
      {main}
    </AppShell>
  );
}
