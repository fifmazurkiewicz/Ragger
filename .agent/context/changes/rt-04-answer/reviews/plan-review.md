# Plan review

Approve. Zakres odpowiada zleceniu; istniejący search zachowuje ACL i etapy.
Pojedynczy wynik nie zmienia pytania. Nie ma rekurencji ani live API w testach.
Metadane sekcji są addytywne, top-level events pozostają zgodne z klientem.
503 przed SSE to świadome zachowanie obecnego kontraktu. Review focus:
kolizje cytatów, mieszane abstencje, odmowa per część, jedna tura, scope abuse.

Amendment: approve routing rewritten standalone follow-ups before fan-out.
Required preservation: one rewrite attempt, no classifier on unresolved follow-ups,
original user question persisted, existing query rewrite trace metadata retained.
API tests exercise standalone compound follow-up and existing conversations suite.
