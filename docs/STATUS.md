# STATUS

**Teraz:** Prolog „The Frost Gate” da się przejść z walką na siatce i lektorem (jeden głos, `narrator_main`).
**Następne:** wrażenia Łukasza z walki i lektora, wybór głosu, strojenie liczb (`docs/RULES.md` §10). Decyzja z planu: czy to jest fajne?

| Etap | Stan |
|---|---|
| 0. Szkielet, Docker, schematy | gotowy, czeka na uruchomienie na Unraidzie |
| 1. Rdzeń tekstowy i walidator | gotowy (bez W102, W202, W203; punkty z awansu nie są jeszcze rozdawane) |
| 2. Mały grywalny wycinek | gotowy, czeka na próbę na Unraidzie |
| 3. Pełna walka i audio | czeka |
| 4. Pełny Prolog i ekran importu | treść Prologu gotowa, import czeka |
| 5. Campaign Studio | czeka |
| 6. Zdarzenia w trakcie gry | czeka |

## Treść od Gemini (`content/campaigns/frost_gate_01/`)

| Element | Stan |
|---|---|
| Biblia świata, postacie, obsada głosów | jest (0.1.0) |
| Graf Prologu (`story.json`) | jest |
| Sceny, starcia, epilogi | jest, 0 błędów walidatora, 16 ostrzeżeń W201 (flagi ustawiane, nigdzie nieczytane) |
| Wzorzec stylu, portrety, tła | do zrobienia |

## Otwarte decyzje

- Głos `narrator_main`: teraz `bm_george` z paczki; Łukasz dostał próbki do wyboru.

## Dziennik

- 2026-12-30: powstały plan, zasady, format paczek i instrukcje dla Gemini.
- 2026-12-30: Etap 0: FastAPI, SQLite z migracją, `schemas.py`, `rng.py`, walidator struktury, Docker, GitHub Actions.
- 2026-12-30: paczka `frost_gate_01` od Gemini w repo; walidator grafu; tekstowy silnik i UI; port 8502.
- 2026-12-30: Etap 2, walka: `combat_engine.py`, `enemy_ai.py`, `battles.py`, plansza na Canvas; rangi wrogów osłabione po symulacji na siatce.
- 2026-12-30: Etap 2, lektor: `tts_service.py` (Kokoro fp32 w obrazie, cache w `audio_cache`), przycisk „Read aloud”. Pierwsza linia ok. 5 s na 4 rdzeniach.
