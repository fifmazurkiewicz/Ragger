# RG-groups-service-api

SimplyBot, uwierzytelniony kluczem API, ma listować, tworzyć i usuwać wyłącznie
grupy przypięte do tego klucza. Operacje wymagają jawnego scope `groups`.
Administrator zachowuje pełny widok i dostaje kaskadowe usuwanie grup.

Kryteria: kontrakt `/v1`, dokumentacja ACL, audyt, limit grup, bezpieczna izolacja
kluczy oraz usunięcie dokumentów i chunków Qdrant.
