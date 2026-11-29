# IDX-01 + AUTH-04
Zlecenie właściciela 2026-11-29: wdrożyć adapter Qdrant zgodny z SH-13,
provisioning przy starcie, centralne ACL fail-closed, index_chunks z gotowymi
wektorami i obowiązkowy test na prawdziwym serwerze 1.16.3. Bez embeddingów,
BM25, endpointów search, płatnych API, zmian innych agentów i merge do main.
Sukces: ponowienie nie duplikuje punktów; odczyt cudzych danych daje zero;
scope nigdy nie zastępuje ACL; błąd indeksu nie potwierdza zakończenia ingestu.
