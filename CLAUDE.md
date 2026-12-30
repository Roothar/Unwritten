# Unwritten

Self-hosted tekstowe cRPG z lektorem i taktyczną walką 2D. Backend: Python + FastAPI + Pydantic v2 + SQLite. Frontend: lekki HTML/JS + Canvas. Hosting: Docker na Unraidzie.
Gra i audio są po angielsku. Dokumentacja i rozmowa z Łukaszem są po polsku. Kod, nazwy i komentarze w kodzie są po angielsku.

## Co czytać (tylko to, czego wymaga zadanie)

- `docs/STATUS.md`: zawsze na początku. Co jest zrobione i co następne.
- `docs/PROJECT_PLAN.md`: architektura, etapy, blueprint Prologu.
- `docs/RULES.md`: przy pracy w `app/engine/` (testy, walka, RNG, progresja).
- `docs/CONTENT_FORMAT.md`: przy schematach, walidatorze, imporcie i plikach JSON.
- `docs/gemini/`: instrukcje dla Gemini. Zmieniaj je razem z formatem treści.

## Zasady nienaruszalne

1. LLM nigdy nie liczy mechaniki. HP, obrażenia, rzuty, testy, ekwipunek, XP i reputacja są wyłącznie w `app/engine/`.
2. Silnik nie zna fabuły. Żadnych nazw postaci, frakcji ani scen w kodzie; wszystko przychodzi z paczki.
3. Żadna treść nie trafia do gry bez Pydantic i `validator.py`. Dotyczy to też importu i Modelu B.
4. SQL tylko w `state_manager.py`.
5. Losowość tylko przez moduł RNG z `docs/RULES.md` §2. Żadnego `random.random()` w silniku.
6. Frontend wysyła akcje i rysuje zwrócony stan. Nie powtarza reguł w JavaScript.
7. Każdy moduł w `app/engine/` ma testy `pytest`, zanim powstanie jego UI.

## Podział pracy i limity

- Treść i grafiki tworzy Gemini. Nie pisz scen ani dialogów, chyba że Łukasz o to poprosi.
- Błędy treści wykrywa skrypt walidatora. Raport wraca do Gemini. Claude poprawia dopiero to, co zostało po dwóch próbach Gemini, i zmienia tylko wskazane miejsca.
- Jeden moduł na wątek. Na co dzień Sonnet; Opus do planowania etapu i trudnych błędów.
- Nie wczytuj całej kampanii do kontekstu. Czytaj raport walidatora i tylko wskazane pliki.

## Na koniec zadania

Zaktualizuj `docs/STATUS.md`. Jeśli zmienił się wzór lub format, popraw w tym samym PR odpowiedni dokument.

Repo może być publiczne: nigdy nie commituj kluczy API, `.env`, zapisów gry ani adresów domowego serwera.
