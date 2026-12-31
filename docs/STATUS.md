# STATUS

**Teraz:** Prolog da się przejść; punkty z awansu się rozdaje; import przyjmuje też paczki `storyline`; Campaign Studio buduje nową kampanię z formularza.
**Następne:** próba Studia z prawdziwym modelem (dotąd sprawdzone tylko z atrapą), wrażenia Łukasza z walki i lektora, strojenie liczb (`docs/RULES.md` §10).

| Etap | Stan |
|---|---|
| 0. Szkielet, Docker, schematy | gotowy, czeka na uruchomienie na Unraidzie |
| 1. Rdzeń tekstowy i walidator | gotowy (bez W102, W202, W203) |
| 2. Mały grywalny wycinek | gotowy, czeka na próbę na Unraidzie |
| 3. Pełna walka i audio | gotowy bez Pipera (role `piper` czyta Kokoro `bm_daniel`), czeka na próbę |
| 4. Pełny Prolog i ekran importu | import i eksport gotowe, także `storyline`; czeka na próbę |
| 5. Campaign Studio | gotowe (ręcznie przez czat albo z serwerem modelu); czeka na próbę z prawdziwym modelem. Bez kolejki audio: lektor nagrywa przy pierwszym odsłuchu |
| 6. Zdarzenia w trakcie gry | czeka |

## Treść od Gemini (`content/campaigns/frost_gate_01/`)

| Element | Stan |
|---|---|
| Biblia świata, postacie, obsada głosów | jest (0.1.0) |
| Graf Prologu (`story.json`) | jest |
| Sceny, starcia, epilogi | jest, 0 błędów walidatora, 16 ostrzeżeń W201 (flagi ustawiane, nigdzie nieczytane) |
| Wzorzec stylu, portrety, tła | do zrobienia |

## Otwarte decyzje

- Brak. Narrator: `bm_george` (wybór Łukasza).

## Dziennik

- 2026-12-30: powstały plan, zasady, format paczek i instrukcje dla Gemini.
- 2026-12-30: Etap 0: FastAPI, SQLite z migracją, `schemas.py`, `rng.py`, walidator struktury, Docker, GitHub Actions.
- 2026-12-30: paczka `frost_gate_01` od Gemini w repo; walidator grafu; tekstowy silnik i UI; port 8502.
- 2026-12-30: Etap 2, walka: `combat_engine.py`, `enemy_ai.py`, `battles.py`, plansza na Canvas; rangi wrogów osłabione po symulacji na siatce.
- 2026-12-30: Etap 2, lektor: `tts_service.py` (Kokoro fp32 w obrazie, cache w `audio_cache`), przycisk „Read aloud”. Pierwsza linia ok. 5 s na 4 rdzeniach.
- 2026-12-30: Etap 3: bomba dymna, petarda, trucizna, oszustwo w pojedynku, obsada głosów, czytanie kluczowych momentów walki, dźwięki w przeglądarce (`sfx.js`).
- 2026-12-30: Etap 4: `pack_service.py`, `/api/library`, sekcja „Campaigns” na ekranie startowym (import z raportem, eksport, usuwanie). Test przechodzi zaimportowany Prolog do wszystkich trzech zakończeń.
- 2026-12-30: po grze Łukasza: pauza lektora (przycisk w rogu), punkty akcji jako kropki nad planszą, nowy wygląd planszy i kart postaci.
- 2026-12-31: nowy wygląd całego UI (ekran startowy, tworzenie postaci z przyciskami +/−, dialogi z awatarami, karty wyborów, panel postaci, układ walki na dwie kolumny). Czcionki Cinzel, EB Garamond i Inter leżą w `app/static/fonts` (OFL), bez internetu. Zmienne stylu i klasy `.panel`, `.btn-primary`, `.btn-ghost` są na początku `style.css`.
- 2026-12-31: Etap 5: Studio (`/studio.html`, `studio.py`, `studio_service.py`, `llm_service.py`), paczki `storyline`, punkty z awansu, eksport JSON Schema. Walidator: typy przedmiotów w ekwipunku towarzyszy, `once` nie liczy się jako wybór zawsze dostępny.
