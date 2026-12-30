# STATUS

**Teraz:** szkielet (Etap 0) gotowy w kodzie. Do sprawdzenia przez Łukasza: uruchomienie na Unraidzie ([README](../README.md)).
**Następne:** Etap 1 (testy, stan, dialogi, walidator grafu, prosty UI, 5 scen testowych).

| Etap | Stan |
|---|---|
| 0. Szkielet, Docker, schematy | gotowy, czeka na uruchomienie na Unraidzie |
| 1. Rdzeń tekstowy i walidator | następny |
| 2. Mały grywalny wycinek | czeka |
| 3. Pełna walka i audio | czeka |
| 4. Pełny Prolog i ekran importu | czeka |
| 5. Campaign Studio | czeka |
| 6. Zdarzenia w trakcie gry | czeka |

## Treść od Gemini (`content/campaigns/frost_gate_01/`)

| Element | Stan |
|---|---|
| Biblia świata, postacie, obsada głosów | do zrobienia |
| Graf Prologu (`story.json`) | do zrobienia |
| Sceny, starcia, epilogi | do zrobienia |
| Wzorzec stylu, portrety, tła | do zrobienia |

## Otwarte decyzje

- Głos `narrator_main`: wybór na słuch w Etapie 2 (`docs/PROJECT_PLAN.md` §7).

## Dziennik

- 2026-12-30: powstały plan, zasady, format paczek i instrukcje dla Gemini.
- 2026-12-30: Etap 0: FastAPI, SQLite z migracją, `schemas.py`, `rng.py`, walidator struktury, Docker, GitHub Actions.
