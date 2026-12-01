# Narzędzia danych PitchDuel / SDF Dashboard

Konwencje (nie zmieniać):
- Wynik meczu w `fx[...]` jest ZAWSZE w zapisie gospodarz:gość i identyczny u obu klubów (`s`). Gra i dashboard sami odwracają go dla drużyny na wyjeździe (`h=0`).
- Gole i asysty żyją w dwóch miejscach: rozbicie rundy `gi["comp|runda"][id]` oraz suma miesięczna `players[].g/a[comp]`. Zmieniaj je razem (robi to `add_results.py`).
- DNP to `"DNP"` w `players[].pts[comp][runda]`; zawodnik z DNP nie ma goli/asyst.
- Po zmianie danych: `refresh_pairs.py` (potem kopia `pairs-YYYY-MM.json` przez `archive_month.py`) i `check.py` ma dać 0 uwag.

Narzędzia:
- `add_results.py wyniki.json [--write] [--ledger KATALOG]` — wpisuje wyniki jednej paczki (punkty, wynik, gole, asysty), waliduje i jest bezpieczny przy ponownym uruchomieniu.
- `check.py` — tylko odczyt, kontrola spójności.
- `refresh_pairs.py [--check]`, `grade.py [--write]`, `archive_month.py` — pary i ocena.
