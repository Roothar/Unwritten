# Unwritten: plan projektu

**Typ:** self-hosted tekstowe cRPG z lektorem i taktyczną walką 2D (inspiracje: *Baldur's Gate*, *Fallout*, *Dragon Age: Origins*, *Roadwarden*).
**Hosting:** kontener Docker na serwerze Unraid, dostęp przez przeglądarkę na PC i tablecie.
**Język gry i audio:** angielski.

**Główna idea:** Unwritten to silnik, który rozgrywa zaimportowane światy i ścieżki fabularne. Świat, bohaterów i założenia tworzy się w samej grze albo w powiązanej aplikacji. Obie drogi dają taką samą paczkę. *The Frost Gate* jest pierwszą taką paczką, a nie częścią silnika.

Dokumenty szczegółowe: [zasady i walka](RULES.md), [format treści i import](CONTENT_FORMAT.md), [Gemini: Scenarzysta](gemini/SCENARZYSTA.md), [Gemini: Grafik](gemini/GRAFIK.md), [stan prac](STATUS.md).

---

## 1. Świat pierwszej kampanii

Struktury, obyczaje i estetyka są w 100% z feudalnej Japonii: klany, zdrady, wasale, klasztory, przemytnicy, mistrzowie miecza bez pana, pojedynki honorowe, zasadzki, wczesna broń palna. **Imiona, rody i miejscowości są europejskie.**

- **Imiona i rody:** krótkie i naturalne dla angielskiego TTS (*Lord Cedric Halden*, *Lady Beatrice Vance*, *Captain Rowan*, *Elena*, *Tobias*, *Brother Martin*, *House Ashford*, *Blackwater Keep*, *Frost Gate*).
- **Tytuły i terminy:** tylko słowa dobrze czytane po angielsku (*Clan*, *Warden*, *High Lord*, *Steward*, *Ronin* lub *Oathless*, *Katana*, *Shrine*, *Keep*, *Footman*, *Longbow*). Bez sufiksów *-sama*, *-dono*, *-gaeshi* i złożonych japońskich zrostów.
- **Słowniczek fonetyczny:** `pronunciation_overrides` w `world_bible.json` podmienia słowa tylko w tekście dla lektora, nigdy na ekranie.

To zasady tej kampanii, nie silnika. Inna paczka może mieć inny świat i inne frakcje.

## 2. Założenia nienaruszalne

1. **Deterministyczna mechanika w Pythonie.** LLM nigdy nie liczy HP, obrażeń, rzutów, testów dialogowych, ekwipunku, XP ani zmian reputacji.
2. **Logika oddzielona od treści.** Silnik czyta tylko JSON kampanii sprawdzony przez Pydantic v2 i walidator.
3. **Liczby należą do silnika.** Treść wybiera broń i wrogów z listy szablonów oraz trudność z ustalonych progów. Nie podaje własnych obrażeń ani HP.
4. **Import jako pierwszorzędna funkcja.** Każda kampania, także nasza, jest paczką w wersjonowanym formacie. Nie ma osobnej ścieżki dla treści wbudowanej.
5. **Odtwarzalność.** Zapis zawiera seed RNG i wersję paczki, więc każdą walkę da się odtworzyć i przetestować.
6. **Model A przed Modelem B.** Najpierw pełna kampania generowana z góry, później małe zdarzenia w trakcie gry. Oba idą przez ten sam walidator.
7. **Darmowy TTS z cache na dysku.** Każda wypowiedź powstaje raz.
8. **Mała obsada głosowa:**
   - `narrator_main`: opisy scen, lokacji, akcji, przejść i wyborów.
   - `narrator_alt`: NPC-e poboczni, strażnicy, kupcy, listy, kodeks. Tempo `0.94–1.06`, a mówcę pokazują nazwa i portret.
   - `companion_1`, `companion_2`, `major_npc_1..3`: osobne głosy tylko dla drużyny i kluczowych postaci.

## 3. Stack i wdrożenie

- **Backend:** Python 3.11+, FastAPI, Pydantic v2, SQLite (WAL, jeden plik).
- **Frontend:** statyczny HTML/CSS, Vanilla JS lub Alpine.js, HTML5 Canvas do walki. Bez kroku budowania.
- **TTS (`TTSProvider`):** `KokoroProvider` (ONNX na CPU, domyślny), `PiperProvider` (lekki, dla `narrator_alt` i trybu deweloperskiego), `EdgeTTSProvider` (opcjonalny, tylko do wcześniejszego wypalania audio).
- **LLM (`LLMProvider`, od Etapu 5):** dowolny endpoint zgodny z OpenAI API, lokalny (Ollama, LM Studio) lub chmurowy, z wymuszonym JSON Schema. Gra bez niego działa normalnie. Prywatne subskrypcje czatów nie są podpinane do serwera.

```yaml
services:
  unwritten:
    build: .
    container_name: unwritten
    restart: unless-stopped
    ports:
      - "8502:8000"
    volumes:
      - /mnt/user/appdata/unwritten/content:/data/content
      - /mnt/user/appdata/unwritten/saves:/data/saves
      - /mnt/user/appdata/unwritten/audio_cache:/data/audio_cache
      - /mnt/user/appdata/unwritten/images:/data/images
    extra_hosts:
      - "host.docker.internal:host-gateway"   # potrzebne na Linuksie, by sięgnąć do LM Studio/Ollama
    environment:
      - DATA_DIR=/data
      - TTS_DEFAULT_PROVIDER=kokoro
      - TTS_ALT_PROVIDER=piper
      - LLM_BASE_URL=          # puste = Studio wyłączone; np. http://host.docker.internal:1234/v1
```

Gra nie ma logowania, więc działa tylko w sieci domowej lub przez VPN. Portu nie wystawiamy do internetu. Klucz API, jeśli będzie, jest tylko w zmiennej środowiskowej na serwerze.

## 4. Struktura repozytorium

```text
unwritten/
├── CLAUDE.md
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── docs/                        # plan, zasady, format, status, instrukcje dla Gemini
├── app/
│   ├── main.py                  # FastAPI, UI i audio
│   ├── config.py
│   ├── api/
│   │   ├── game_routes.py       # start, zapis/odczyt, wybory, drużyna, ekwipunek
│   │   ├── combat_routes.py     # ruch, atak, postawa, tura AI
│   │   ├── audio_routes.py      # /api/audio/{hash}, stan kolejki
│   │   ├── pack_routes.py       # import, eksport, lista i usuwanie paczek
│   │   └── studio_routes.py     # Campaign Studio
│   ├── engine/
│   │   ├── schemas.py           # kontrakty Pydantic, wspólne dla gry i aplikacji
│   │   ├── presets.py           # broń, pancerze, rangi wrogów (jedyne miejsce z liczbami)
│   │   ├── rng.py               # losowość z seeda
│   │   ├── rules_engine.py      # testy, XP, poziomy, łupy
│   │   ├── state_manager.py     # SQLite, flagi, reputacja, approval
│   │   ├── dialogue_runner.py   # warunki, przejścia, efekty, banter
│   │   ├── combat_engine.py
│   │   ├── enemy_ai.py
│   │   └── validator.py         # paczki i zdarzenia Modelu B
│   ├── services/
│   │   ├── pack_service.py      # bezpieczne rozpakowanie, instalacja, eksport
│   │   ├── tts_service.py
│   │   ├── audio_baker.py
│   │   ├── llm_service.py
│   │   └── campaign_generator.py
│   ├── tools/validate_pack.py   # walidator z linii poleceń
│   └── static/                  # index.html, css/, js/ (app, combat_canvas, studio)
├── content/campaigns/frost_gate_01/   # źródło pierwszej paczki, wyniki od Gemini
└── tests/
```

Repo trzyma źródła kampanii w `content/`. Katalog `/data` na Unraidzie trzyma zainstalowane paczki, zapisy i cache, i nigdy nie trafia do repo.

## 5. System RPG

Wzory, tabele i progi są w [RULES.md](RULES.md). W skrócie:

- **6 atrybutów (1–10, bazowo 5):** Might, Agility, Focus, Cunning, Presence, Resolve.
- **10 umiejętności (0–6):** etiquette, persuasion, intimidation, deception, perception, stealth, lore_medicine, tactics, bladework, ranged.
- **Testy:** `1d20 + modyfikator + umiejętność >= DC`. UI zawsze pokazuje dokładny procent z Pythona.
- **Reputacja:** Honor oraz osobna reputacja każdej frakcji. W Prologu: House Halden, The Ash Order, Black Lanterns, Salt & Iron Guild.
- **Drużyna:** gracz i maks. 2 towarzyszy z kartą do walki, głosem, Approval, dwiema cechami i banterem.
- **Progresja:** równa nagroda za walkę, skradanie i dyplomację.

## 6. Walka

Siatka 10×8 lub 8×8, pojedynek 6×4. 4 AP na turę, postawy High/Guard/Flow, pasek Poise, osłony, dym, deterministyczne AI czterech archetypów. Pełne zasady: [RULES.md](RULES.md) §5–9.

**Dźwięk w walce:** SFX dla każdej akcji. Lektor czyta tylko intro, trafienie krytyczne, przełamanie Poise kluczowej postaci, śmierć bossa i podsumowanie. Zwykłe ataki idą do logu.

## 7. Audio i cache TTS

Scena jest listą segmentów. Każdy ma jednego mówcę, więc narrację czyta narrator, a kwestię postać. Odtwarzacz puszcza segmenty po kolei.

```text
audio_hash = sha256(f"{provider}|{model_version}|{voice_id}|{speed:.2f}|{final_tts_text}")
file_path  = /data/audio_cache/{campaign_id}/{audio_hash}.ogg
```

- `final_tts_text` to tekst po zastosowaniu słowniczka fonetycznego. Zmiana wymowy lub modelu tworzy nowy plik.
- Brakujące audio nigdy nie blokuje gry: tekst pojawia się od razu, a plik trafia na początek kolejki.
- OGG działa w Safari na iPadzie od wersji 18.4 ([caniuse](https://caniuse.com/ogg-vorbis)). `AUDIO_FORMAT=mp3` jest zapasem dla starszego tabletu.

**Głosy do wyboru na słuch w Etapie 2.** Autorzy Kokoro sami oceniają głosy ([VOICES.md](https://huggingface.co/hexgrad/Kokoro-82M/blob/main/VOICES.md)): `af_heart` A, `bf_emma` B-, `am_michael` C+, `am_fenrir` C+, `bm_george` C, `bm_lewis` D+. Pierwotny wybór `bm_lewis` dla Lorda Cedrica może więc brzmieć słabo i warto go porównać z `am_fenrir`. Ten sam dokument ostrzega, że bardzo krótkie wypowiedzi brzmią gorzej, a bardzo długie są czytane za szybko. Dlatego segment ma mieć 8–60 słów.

## 8. Kampanie: tworzenie, import, generator

Pełny kontrakt: [CONTENT_FORMAT.md](CONTENT_FORMAT.md).

**Paczka `.unwritten`** to ZIP z `manifest.json`, treścią JSON i opcjonalnymi grafikami. Ma dwa rodzaje:
- `world`: kompletny świat z co najmniej jedną grywalną historią,
- `storyline`: nowa ścieżka fabularna do już zainstalowanego świata.

**Trzy źródła, jedna bramka:**

```text
Gemini (teraz)            ─┐
Campaign Studio w grze     ├─→ paczka → walidator → instalacja → gra
powiązana aplikacja        ─┘
```

Powiązana aplikacja korzysta z tego samego `schemas.py` (lub wyeksportowanego z niego JSON Schema), więc nie powstaje drugi format.

### Model A: Campaign Studio
1. **Formularz:** klimat, ton, liczba aktów, 3–4 frakcje, 2 towarzyszy, główny konflikt, trudność.
2. **Świat i graf:** LLM zwraca tylko biblię świata, encje i szkielet scen z min. 2–3 drogami rozwiązania.
3. **Walidator:** błędy wracają do LLM, maks. 3 automatyczne próby, potem ręczna edycja.

Studio działa na dwa sposoby: z serwerem modelu (`LLM_BASE_URL`) pisze samo, a bez niego pokazuje gotowe zapytanie do wklejenia w czat i przyjmuje wklejoną odpowiedź. Schemat jest w treści zapytania, a bramką jest walidator, nie tryb JSON Schema po stronie serwera modelu.
4. **Dialogi:** LLM wypełnia tekst zatwierdzonego grafu. Nie może zmienić ID, przejść ani efektów.
5. **Audio:** kolejka wypala brakujące pliki.

### Model B: zdarzenia w trakcie gry
- Na żądanie gracza backend wysyła skrócony stan: `active_flags`, `reputation`, `party_status`, `last_5_events`, `available_loot_tier`.
- LLM zwraca tylko izolowane mikrozadanie (3–6 scen) lub starcie.
- Biała lista efektów: zakaz zmiany flag `main_`, usuwania kluczowych NPC-ów i przekraczania limitu nagród dla poziomu.
- Wygenerowane zdarzenie jest zapisywane w save, więc po wczytaniu jest takie samo.

## 9. Pierwsza kampania: Prolog "The Frost Gate"

**Czas:** 30–45 minut. **Cel:** sprawdzić dialogi, głosy, Honor, towarzyszy, 2 starcia i epilog z flag.

- **Miejsce:** przełęcz i przygraniczny zamek *Frost Gate*, odcięte zamiecią na granicy dwóch zwaśnionych rodów.
- **Konflikt:** *Lord Cedric Halden* zamyka most po skrytobójstwie brata. Podejrzani są posłowie *Ash Order* i przemytnicy z *Black Lanterns*. Gracz, wysłannik bez pana lub posłaniec neutralnej rady, musi przejść przełęcz i zdecydować, kto odpowie za zabójstwo.
- **Postacie:** *Elena* (szermierka, honorowa), *Tobias* (zwiadowca i alchemik, pragmatyczny), *Lord Cedric Halden* (zgorzkniały strażnik twierdzy), *Captain Rowan*, *Brother Martin*, *Lady Beatrice Vance*.
- **Zadania poboczne:**
  1. *The Missing Powder Ledger:* dowód w magazynie *Salt & Iron Guild* ujawnia finansistę zabójstwa albo pozwala szantażować kupców.
  2. *The Bleeding Courier:* ranny posłaniec przy kapliczce (test `lore_medicine` lub opatrunek) daje pieczęć do legalnego przejścia albo hasło do podziemnej furty.
- **Trzy drogi finału:**
  1. **Honor:** dowody przed Lordem Cedricem i pojedynek 1v1 z mordercą lub jego obrońcą.
  2. **Dyplomacja:** układ z Lady Beatrice i Ash Order odsuwa Cedrica bez rozlewu krwi.
  3. **Cień i ogień:** sabotaż z Black Lanterns, nocna walka na moście (10×8, dym i osłony), ucieczka w zamieć.
- **Epilog:** 4 slajdy z `narrator_main` złożone z flag `main_frost_gate_holder`, `elena_status`, `tobias_status` i poziomu Honoru.
- **Rozmiar:** ok. 25–35 scen. Każda z trzech dróg musi być możliwa bez wygrania konkretnego rzutu.

## 10. Etapy

Kolejność zmieniona tak, by jak najwcześniej sprawdzić, czy gra jest fajna. Gemini pracuje równolegle i nie czeka na Claude.

| Etap | Claude | Gemini | Gotowe, gdy |
|---|---|---|---|
| **0. Szkielet** | Repo, Docker, FastAPI, SQLite, `schemas.py`, `rng.py`, sprawdzanie struktury JSON w GitHub Actions | Biblia świata, postacie, wzorzec stylu | Kontener działa na Unraidzie, a wrzucony JSON dostaje raport |
| **1. Rdzeń tekstowy** | Testy, stan, dialogi, pełny walidator grafu, prosty UI, 5 scen testowych | Graf Prologu, portrety | 5 scen da się przejść, zapisać i wczytać |
| **2. Grywalny wycinek** | Podstawowa walka (ruch, ciosy, postawy, Poise, osłony, AI `swordsman`) i Kokoro z jednym głosem | Treść 5 scen wycinka | 5 scen, 1 walka, 1 głos. **Decyzja: czy to jest fajne?** |
| **3. Pełna walka i audio** | Pozostałe AI, dym, przedmioty, pojedynek, cała obsada, Piper, kolejka audio, SFX | Reszta scen Prologu, tła | 2 rodzaje starć działają, audio z cache |
| **4. Prolog i import** | Ekran importu i eksportu paczek, poprawki trudnych błędów treści | Epilogi, banter, poprawki z raportów | Prolog zaimportowany jako paczka, każda z trzech dróg prowadzi do końca |
| **5. Campaign Studio** | Generator Modelu A w grze, eksport JSON Schema dla aplikacji | Testowe światy | Nowy akt powstaje z formularza i przechodzi walidator |
| **6. Zdarzenia w grze** | Model B z białą listą, decyzja o powiązanej aplikacji | Szablony zdarzeń | Zdarzenie poboczne nie psuje głównego wątku |

Etap 5 zaczyna się dopiero, gdy Prolog okaże się dobry. Powiązana aplikacja może powstać po ustabilizowaniu formatu, czyli po Etapie 4.

## 11. Kto co robi

| Kto | Zakres |
|---|---|
| **Gemini Scenarzysta** | Świat, postacie, sceny, dialogi, banter, epilogi, opisy przedmiotów |
| **Gemini Grafik** | Portrety, tła, ikony |
| **Walidator (skrypt)** | Sprawdza każdy plik i pisze raport gotowy do wklejenia. Nie zużywa limitów |
| **Claude** | Silnik, walka, testy, format, oraz błędy treści, z którymi Gemini nie poradzi sobie w dwóch próbach |
| **Łukasz** | Przenosi wyniki do repo, akceptuje kierunek fabuły, wdraża na Unraidzie, gra |

**Obieg treści:** Gemini daje plik z podaną ścieżką → Łukasz wrzuca go do `content/campaigns/frost_gate_01/` → GitHub Actions pokazuje raport → raport wraca do Gemini. Do końca Etapu 0 raportu jeszcze nie ma. Można wtedy tworzyć biblię, postacie i styl, ale nie warto pisać wszystkich scen na zapas.

## 12. Zasady pracy z AI

- Matematyka mieszka wyłącznie w `app/engine/`.
- Brak bezpośredniego SQL poza `state_manager.py`.
- Żaden JSON nie trafia do gry bez Pydantic i walidatora.
- Tekst na ekranie i tekst dla lektora to osobne pola. W walce lektor czyta tylko zdarzenia kluczowe.
- UI wysyła akcje i rysuje stan. Nie powtarza reguł.
- Testy powstają przed UI modułu.
- Jeden moduł na wątek, bez wczytywania całego repo i całej kampanii.
