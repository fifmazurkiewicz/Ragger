import { AccountFeature } from "./features/auth/AccountFeature";
import { UserBar } from "./features/auth/UserBar";
import { useAuthSession } from "./features/auth/useAuthSession";
import { AdminFeature } from "./features/admin/AdminFeature";
import { DocumentCatalogFeature } from "./features/documents/DocumentCatalogFeature";
import { DocumentChunksFeature } from "./features/documents/DocumentChunksFeature";
import { DocumentIngestTracePanel } from "./features/documents/DocumentIngestTracePanel";
import { DocumentChunkingFeature } from "./features/documents/DocumentChunkingFeature";
import {
  aggregateDocumentChunks,
  ingestTraceChunkCount,
} from "./features/documents/documentChunkAggregates";
import { useMemo } from "react";
import { IngestFeature } from "./features/ingest/IngestFeature";
import { useUploadGroupOptions } from "./features/ingest/useUploadGroupOptions";
import { ChatAnswerFeature } from "./features/chat/ChatAnswerFeature";
import { SearchFeature } from "./features/search/SearchFeature";
import { useRaggerWorkspace } from "./features/useRaggerWorkspace";
import { AppShell } from "./shell/AppShell";
import { QualityPage } from "./features/quality/QualityPage";
import { LabPage } from "./features/lab/LabPage";
import { SearchSimplyPage } from "./features/searchSimply/SearchSimplyPage";

export default function App() {
  const ws = useRaggerWorkspace();
  const auth = useAuthSession();
  const uploadGroups = useUploadGroupOptions(auth);
  const catalogGroupNames = useMemo(
    () =>
      Object.fromEntries(uploadGroups.groups.map((g) => [g.group_id, g.name])),
    [uploadGroups.groups],
  );
  const chunkAggregate = useMemo(
    () => aggregateDocumentChunks(ws.chunks),
    [ws.chunks],
  );

  let main: React.ReactNode;
  switch (ws.activeNav) {
    case "documents":
      main = (
        <>
          <header className="mb-6 border-b border-slate-200 pb-4">
            <h1 className="text-2xl font-semibold tracking-tight">
              Dokumenty · katalog, upload i chunki
            </h1>
            <p className="mt-1 text-sm text-slate-600">
              Katalog z filtrem miejsca, upload do prywatnego katalogu albo
              grupy, kosz i wersje dokumentów.
            </p>
          </header>
          <div className="grid gap-6">
            <DocumentCatalogFeature
              view={ws.catalogView}
              onViewChange={ws.setCatalogView}
              listTarget={ws.catalogListTarget}
              onListTargetChange={ws.setCatalogListTarget}
              items={ws.catalogItems}
              loading={ws.catalogLoading}
              error={ws.catalogError}
              activeDocId={ws.activeDocId}
              busyDocId={ws.catalogBusyDocId}
              onRefresh={() => void ws.refreshCatalog()}
              onSelect={ws.selectDocument}
              onTrash={(docId, title) =>
                void ws.trashCatalogDocument(docId, title)
              }
              onRestore={(docId) => void ws.restoreCatalogDocument(docId)}
              onPurge={(docId, title) =>
                void ws.purgeCatalogDocument(docId, title)
              }
              onReplace={(docId, file) =>
                void ws.replaceCatalogDocument(docId, file)
              }
              catalogChunkCounts={ws.catalogChunkCounts}
              catalogGroupNames={catalogGroupNames}
            />
            <IngestFeature
              uploadBusy={ws.uploadBusy}
              uploadError={ws.uploadError}
              uploadRows={ws.uploadRows}
              uploadBatchId={ws.uploadBatchId}
              uploadIdempotencyReplayed={ws.uploadIdempotencyReplayed}
              activeDocId={ws.activeDocId}
              onUpload={(files) => void ws.onUpload(files)}
              onSelectDocument={ws.selectDocument}
              onCancelJob={(jobId) => void ws.onCancelIngestJob(jobId)}
              cancelBusyJobId={ws.cancelBusyJobId}
              uploadTarget={ws.uploadTarget}
              onUploadTargetChange={ws.setUploadTarget}
              uploadGroupOptions={uploadGroups.groups}
              uploadGroupsLoading={uploadGroups.loading}
            />
            <DocumentIngestTracePanel
              ingest={ws.documentIngest}
              loading={ws.documentIngestLoading}
              error={ws.documentIngestError}
            />
            <DocumentChunkingFeature
              activeDocId={ws.activeDocId}
              activeDocCompleted={ws.activeDocCompleted}
              stats={ws.chunks.length > 0 ? chunkAggregate : null}
              statsLoading={ws.chunksLoading}
              ingestChunkCount={ingestTraceChunkCount(ws.documentIngest)}
              activeProfile={ws.chunkProfile}
              onProfileChange={ws.onChunkProfileChange}
            />
            <DocumentChunksFeature
              key={ws.activeDocId ?? "no-doc"}
              activeDocId={ws.activeDocId}
              activeDocCompleted={ws.activeDocCompleted}
              activeJobStatus={ws.activeDocRow?.job}
              ingestConnectingHint={ws.activeDocRow?.connectingHint}
              ingestStreamError={ws.activeDocRow?.streamError}
              chunks={ws.chunks}
              chunksLoading={ws.chunksLoading}
              chunksError={ws.chunksError}
              chunksPendingIngest={ws.chunksPendingIngest}
              chunksInTrash={ws.chunksInTrash}
              chunksNextOffset={ws.chunksNextOffset}
              onLoadMore={() =>
                ws.activeDocId &&
                ws.chunksNextOffset != null &&
                void ws.loadChunks(ws.activeDocId, ws.chunksNextOffset, true)
              }
            />
          </div>
        </>
      );
      break;
    case "answer":
      main = (
        <>
          <header className="mb-6 border-b border-slate-200 pb-4">
            <h1 className="text-2xl font-semibold tracking-tight">
              Answer · Rozmowy
            </h1>
            <p className="mt-1 text-sm text-slate-600">
              Zadawaj pytania i wracaj do zapisanej historii odpowiedzi.
            </p>
          </header>
          <ChatAnswerFeature
            auth={auth}
            conversations={ws.conversations}
            conversationsLoading={ws.conversationsLoading}
            conversationsError={ws.conversationsError}
            activeConversationId={ws.activeConversationId}
            conversationDetail={ws.conversationDetail}
            conversationDetailLoading={ws.conversationDetailLoading}
            onNewConversation={() => void ws.newConversation()}
            onSelectConversation={ws.selectConversation}
            onDeleteConversation={(id) => void ws.deleteConversationById(id)}
            query={ws.query}
            onQueryChange={ws.setQuery}
            onAnswer={() => void ws.onAnswer()}
            queryPipeline={ws.queryPipeline}
            onQueryPipelineChange={ws.onQueryPipelineChange}
            answerStreamTokens={ws.answerStreamTokens}
            onAnswerStreamTokensChange={ws.onAnswerStreamTokensChange}
            answerBusy={ws.answerBusy}
            answerError={ws.answerError}
            answerPhase={ws.answerPhase}
            fragments={ws.answerFragments}
            answer={ws.answerPayload}
            answerStreamText={ws.answerStreamText}
            traceId={ws.answerTraceId}
            answerQueryClass={ws.answerQueryClass}
            answerRewrittenQuery={ws.answerRewrittenQuery}
            answerTimingsMs={ws.answerTimingsMs}
            answerDegraded={ws.answerDegraded}
            pendingQuestion={ws.pendingAnswerQuestion}
            diagnosticMode={ws.diagnosticMode}
            onDiagnosticModeChange={ws.onDiagnosticModeChange}
            answerSearchTrace={ws.answerSearchTrace}
            answerDecisionRejected={ws.answerDecisionRejected}
          />
        </>
      );
      break;
    case "quality":
      main = <QualityPage />;
      break;
    case "laboratorium":
      main = <LabPage />;
      break;
    case "searchSimply":
      main = <SearchSimplyPage groups={uploadGroups.groups} />;
      break;
    case "admin":
      main = (
        <>
          <header className="mb-6 border-b border-slate-200 pb-4">
            <h1 className="text-2xl font-semibold tracking-tight">
              Admin · aplikacje i grupy
            </h1>
            <p className="mt-1 text-sm text-slate-600">
              ACL i klucze API (AUTH-06). UI-01 logowanie (#133); wycinek UI-04:
              lista kluczy i unieważnianie — użytkownicy po AUTH-03.
            </p>
          </header>
          <AdminFeature />
        </>
      );
      break;
    case "account":
      main = (
        <>
          <header className="mb-6 border-b border-slate-200 pb-4">
            <h1 className="text-2xl font-semibold tracking-tight">
              Konto · logowanie i hasło
            </h1>
            <p className="mt-1 text-sm text-slate-600">
              UI-01: konto użytkownika (
              <code className="text-xs">/v1/auth/*</code>, AUTH-02). Logowanie
              admina z env jest w zakładce Admin.
            </p>
          </header>
          <AccountFeature auth={auth} />
        </>
      );
      break;
    case "search":
    default:
      main = (
        <>
          <header className="mb-6 border-b border-slate-200 pb-4">
            <h1 className="text-2xl font-semibold tracking-tight">
              Search · {ws.searchTitleSuffix}
            </h1>
            <p className="mt-1 text-sm text-slate-600">
              <code className="text-xs">POST /v1/search</code> — fragmenty BM25
              / kNN / RRF. Upload PDF jest w zakładce Dokumenty; odpowiedź LLM w
              Answer (D-120).
            </p>
          </header>
          <SearchFeature
            auth={auth}
            query={ws.query}
            onQueryChange={ws.setQuery}
            onSearch={() => void ws.onSearch()}
            queryPipeline={ws.queryPipeline}
            onQueryPipelineChange={ws.onQueryPipelineChange}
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
            searchDecisionRejected={ws.searchDecisionRejected}
            searchTrace={ws.searchTrace}
            traceId={ws.traceId}
            searchQueryClass={ws.searchQueryClass}
            searchAbstain={ws.searchAbstain}
            searchAbstainMessage={ws.searchAbstainMessage}
            fragments={ws.fragments}
            searchFeedbackVote={ws.searchFeedbackVote}
            onSearchFeedback={ws.onSearchFeedback}
          />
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
      userBar={
        <UserBar auth={auth} onOpenAccount={() => ws.setActiveNav("account")} />
      }
    >
      {main}
    </AppShell>
  );
}
