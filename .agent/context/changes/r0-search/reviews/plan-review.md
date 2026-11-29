# Plan review

Approve. Kontrakt API i ryzyka D-116 pokryte. Przyczyny REV-01: upsert zmienia ACL po istniejącym ID; REV-02: SQLite nadaje ID ponownie bez związku z kolekcją. Guard owner + epoka słownika usuwają przyczynę. Testy mają potwierdzić odmowę i zachowanie danych. Brak płatnych testów; provider fake tylko na granicy, Qdrant prawdziwy. Akceptacja: zaakceptowane przez koordynatora.
