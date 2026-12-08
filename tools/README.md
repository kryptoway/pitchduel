# Narzędzia danych PitchDuel / SDF Dashboard

Konwencje (nie zmieniać):
- Wynik meczu w `fx[...]` jest ZAWSZE w zapisie gospodarz:gość i identyczny u obu klubów (`s`). Gra i dashboard sami odwracają go dla drużyny na wyjeździe (`h=0`).
- Gole i asysty żyją w dwóch miejscach: rozbicie rundy `gi["comp|runda"][id]` oraz suma miesięczna `players[].g/a[comp]`. Zmieniaj je razem (robi to `add_results.py`).
- DNP to `"DNP"` w `players[].pts[comp][runda]`; zawodnik z DNP nie ma goli/asyst.
- Po zmianie danych: `refresh_pairs.py` (potem kopia `pairs-YYYY-MM.json` przez `archive_month.py`) i `check.py` ma dać 0 uwag.

Narzędzia:
- `add_results.py wyniki.json [--write] [--ledger KATALOG]` — wpisuje wyniki jednej paczki (punkty, wynik, gole, asysty), waliduje i jest bezpieczny przy ponownym uruchomieniu.
- `add_cards.py kartki.json [--write]` — kartki zolte/czerwone per runda do `DATA.cd["comp|runda"][id]={y,r}` (kolumny 🟨🟥 w dashboardzie tylko dla Pro; Pts/min liczy sie z minutes.json z gałęzi `minutes-data`).
- `check.py` — tylko odczyt, kontrola spójności.
- `refresh_pairs.py [--check]`, `grade.py [--write]`, `archive_month.py` — pary i ocena.

- `lineups.py prev.json out.json` — składy przed meczem (workflow `lineups.yml`, co 5 min, wynik na gałęzi `lineups-data`). Dla meczów z `status.json` w oknie od 70 do 10 min przed startem pyta źródła co ok. 10 min, aż skład będzie znany (potem przestaje pytać o ten mecz); zapisuje per zawodnik `xi` / `bench` / `out` (poza kadrą meczową; tylko gdy pewne, przy niejednoznacznym nazwisku brak etykiety). Źródła: `LINEUP_SOURCES=apif` (API-Football, klucz w sekrecie `API_FOOTBALL_KEY`), opcjonalnie `espn` (publiczny, nieoficjalny, eksperymentalny — włączać dopiero po teście w Actions). Własny dzienny bezpiecznik `LINEUP_LIMIT` (domyślnie 40). Dashboard pokazuje znacznik przy zawodniku i w pasku statusu.
- `parse_ev.py zdarzenia.txt COMP RUNDA out.json` — zamienia zdarzenia meczów ze sport.fun (strzelcy i asystenci) na plik dla `add_results.py`.
- `odds.py` — pobiera szacunki wyniku meczu (wygrana/remis/porażka, %) z publicznego API Polymarket (bez klucza), dla meczów ze `status.json`; workflow `odds.yml` co 3 h → `odds.json` na gałęzi `odds-data`; po starcie meczu ostatni szacunek zostaje zamrożony. Dashboard pokazuje je w statusie zawodnika („Match odds").
- `history.py` — archiwum do analizy (dopisywane, nie nadpisywane): gałąź `odds-history` (plik odds-history.jsonl, wiersz przy każdej zmianie szans meczu; ostatni wiersz przed meczem = closing line) i `lineups-history` (lineups-history.jsonl, jeden wiersz na mecz: XI i ławka). Wyniki i punkty zostają w dashboard.html — łącz po kluczu `data godz|klub`.
