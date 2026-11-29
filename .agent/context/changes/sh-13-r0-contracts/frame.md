# Problem

SH-13 blokuje równoległą implementację ingestu, indeksu i UI: istniejący OpenAPI
opisuje search, ale nie ustala chunka, indeksowania, persistence i ingest SSE.
Odbiorcy: Cursor i wykonawca wyszukiwania. Sukces: wspólne sprawdzalne kontrakty,
bez implementacji pipeline'u. Zakres i branch określa zadanie właściciela.
Nie zakładamy, że istnieje już ingest lub modele — backend ma tylko skeleton.
