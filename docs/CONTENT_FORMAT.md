# Unwritten: format treści i paczek (1.0)

Ten kontrakt obowiązuje Gemini, Campaign Studio, powiązaną aplikację i ręczną edycję. Teksty dla gracza są po angielsku.

## 1. Paczka

Plik `{id}-{version}.unwritten` to zwykły ZIP. W repo ta sama struktura leży rozpakowana w `content/campaigns/{id}/`.

```text
frost_gate_01/
├── manifest.json
├── world_bible.json      # świat, frakcje, wymowa
├── voice_cast.json       # role głosowe
├── entities.json         # npcs, companions, enemies, items
├── story.json            # start, flagi, akty
├── act_0/
│   ├── scenes/           # dowolna liczba plików, np. 01_arrival.json
│   └── encounters.json
├── epilogues.json
└── images/
    ├── portraits/        # {id postaci}.png
    ├── backgrounds/      # {id tła}.png
    └── items/            # {id przedmiotu}.png, opcjonalne
```

| `kind` | Co zawiera |
|---|---|
| `world` | wszystkie pliki powyżej; da się zagrać od razu |
| `storyline` | `manifest.json`, `story.json`, akty i `epilogues.json`; opcjonalnie `entities.json` i `voice_cast.json` z nowymi wpisami. Świat pochodzi z paczki wskazanej w `requires` |

`storyline` może używać ID ze świata i dodawać nowe, ale nie może nadpisać istniejących (błąd E201). Ma własny start i zaczyna nową grę. Nie zawiera `world_bible.json`. Import wymaga, żeby świat z `requires` był już zainstalowany; gra bierze jego najnowszą pasującą wersję. Świata, na którym stoi zainstalowana historia, nie da się usunąć. Id historii nie może być takie jak id świata.

```json
{
  "format": "unwritten-pack",
  "format_version": "1.0",
  "kind": "world",
  "id": "frost_gate_01",
  "version": "0.1.0",
  "title": "The Frost Gate",
  "description": "A blizzard, a closed bridge and a murdered lord.",
  "language": "en",
  "author": "Unwritten",
  "requires": null
}
```

W `storyline` pole `requires` ma postać `{ "id": "frost_gate_01", "version": "0.1.0" }` i oznacza tę wersję lub nowszą z tym samym pierwszym numerem.

### Import krok po kroku

1. **Rozpakowanie do katalogu tymczasowego.** Limity: 200 MB pliku, 500 MB po rozpakowaniu, 2000 plików. Tylko `.json`, `.png`, `.webp`, `.jpg`. Odrzucane są ścieżki bezwzględne, `..`, dowiązania, pliki ukryte i pliki spoza struktury. ZIP całego folderu paczki (jeden katalog nadrzędny) też jest przyjmowany, a śmieci systemowe (`__MACOSX`, `.DS_Store`, `Thumbs.db`) są pomijane.
2. **Wersja formatu.** Obsługiwana jest tylko `1.0`; inna wersja to odmowa z informacją, co zaktualizować. Migracje pojawią się razem z drugą wersją formatu.
3. **Pydantic**, potem **walidator** (§9).
4. **Podsumowanie dla gracza:** tytuł, rozmiar, ostrzeżenia, brakujące grafiki.
5. **Instalacja jednym przeniesieniem** do `/data/content/campaigns/{id}/{version}/`. Błąd na dowolnym kroku nie zostawia śladów. Ta sama wersja z tą samą zawartością (także obrazkami) nie instaluje się drugi raz, a ta sama wersja z inną zawartością jest odrzucana: trzeba podnieść `version`.
6. **Audio** powstaje przy pierwszym odsłuchaniu (kolejki jeszcze nie ma). Grać można od razu.

Paczka to dane, nigdy kod. UI wstawia teksty jako zwykły tekst, nie HTML. Paczka nie zawiera audio, bo powstaje na serwerze. Zapis gry pamięta ID, wersję i hash paczki, więc nowa wersja instaluje się obok i nie psuje trwającej gry.

## 2. Zasady ogólne

- ID: małe litery, cyfry i `_`, zaczyna się literą, maks. 48 znaków, unikalne w swoim rodzaju.
- Nieznane pole to błąd. Dzięki temu literówka nie przejdzie po cichu.
- Pola opcjonalne można pominąć. Nie wpisuj `null` ani pustych list.
- Czysty JSON: bez komentarzy i przecinków na końcu.
- **Treść nie podaje HP, obrażeń, AP ani procentów.** Wybiera `base`, `tier` i `rank` z list; liczby dodaje silnik.
- ID mówcy `narrator` i `player` oraz ID zaczynające się od `@` są zarezerwowane.

## 3. `world_bible.json`

```json
{
  "name": "The Frozen Marches",
  "summary": "Two clans watch each other across a single bridge.",
  "tone": ["restrained", "tense", "melancholic"],
  "factions": [
    { "id": "house_halden", "name": "House Halden", "description": "The ruling clan of the pass. Tradition and steel." },
    { "id": "ash_order", "name": "The Ash Order", "description": "Monks, arbiters of law and chroniclers." },
    { "id": "black_lanterns", "name": "Black Lanterns", "description": "Spies, sellswords and oathless blades." },
    { "id": "salt_iron_guild", "name": "Salt & Iron Guild", "description": "Merchants who control salt, powder and firearms." }
  ],
  "facts": ["Lord Cedric's brother was murdered three nights ago."],
  "pronunciation_overrides": { "Halden": "Hall-den" }
}
```

`facts` to ustalone fakty, z którymi żadna scena nie może być sprzeczna.

## 4. `voice_cast.json`

```json
{
  "roles": {
    "narrator_main": { "provider": "kokoro", "voice_id": "bm_george", "speed": 0.98 },
    "narrator_alt": { "provider": "piper", "voice_id": "en_GB-alan-medium", "speed": 1.0 },
    "companion_elena": { "provider": "kokoro", "voice_id": "bf_emma", "speed": 1.02 },
    "companion_tobias": { "provider": "kokoro", "voice_id": "am_michael", "speed": 1.04 },
    "lord_cedric": { "provider": "kokoro", "voice_id": "bm_lewis", "speed": 0.92 }
  }
}
```

`narrator_main` i `narrator_alt` są wymagane. Poza nimi najwyżej 5 ról. `speed`: 0.85–1.15.

## 5. `entities.json`

```json
{
  "npcs": [
    { "id": "captain_rowan", "name": "Captain Rowan", "description": "Commander of the bridge watch.", "voice_role": "narrator_alt", "voice_speed": 0.96, "faction": "house_halden", "key": true }
  ],
  "companions": [
    {
      "id": "elena", "name": "Elena", "description": "A sword-sister who left her clan but kept its code.",
      "voice_role": "companion_elena", "traits": ["honorable", "blunt"],
      "attributes": { "MGT": 6, "AGI": 6, "FOC": 7, "CUN": 4, "PRE": 6, "RES": 7 },
      "skills": { "bladework": 3, "etiquette": 2, "perception": 1 },
      "trusted_bonus": "etiquette",
      "equipment": { "main_weapon": "elena_blade", "armor": "worn_lamellar" }
    }
  ],
  "enemies": [
    { "id": "rowan_duelist", "name": "Captain Rowan", "archetype": "swordsman", "rank": "elite", "weapon": "katana", "npc": "captain_rowan" },
    { "id": "bridge_guard", "name": "Bridge Guard", "archetype": "spearman", "rank": "soldier", "weapon": "spear" }
  ],
  "items": [
    { "id": "elena_blade", "name": "Oathkeeper", "description": "Plain, straight and sharp.", "type": "weapon", "base": "katana", "tier": 0, "value": 40 },
    { "id": "worn_lamellar", "name": "Worn Lamellar", "description": "Patched more than once.", "type": "armor", "base": "lamellar", "value": 30 },
    { "id": "ash_travel_seal", "name": "Ash Order Travel Seal", "description": "Grants passage under temple law.", "type": "key" },
    { "id": "rowan_signet", "name": "Rowan's Signet", "description": "Given, not taken.", "type": "talisman", "bonus_skill": "etiquette", "value": 60 }
  ]
}
```

| Pole | Dozwolone wartości |
|---|---|
| Atrybuty | `MGT` `AGI` `FOC` `CUN` `PRE` `RES`; towarzysz: suma 36, każdy 3–8 |
| Umiejętności | `etiquette` `persuasion` `intimidation` `deception` `perception` `stealth` `lore_medicine` `tactics` `bladework` `ranged`; towarzysz: suma 6, każda maks. 3 |
| `archetype` | `swordsman` `spearman` `marksman` `shinobi` |
| `rank` | `minion` `soldier` `elite` `boss` |
| `type` + `base` | `weapon`: `katana` `dagger` `spear` `longbow` `musket`. `armor`: `cloth` `leather` `lamellar` `heavy_plate`. `consumable`: `healing_poultice` `smoke_bomb` `blade_venom` `firecracker` |
| `type` bez `base` | `talisman` (daje +1 do `bonus_skill`), `key`, `document` |
| `tier` | tylko broń, 0–3; w pierwszym akcie maks. 1 |
| `value` | cena w srebrze, 0–500 |

`key: true` oznacza postać, której Model B nie może usunąć. Portret postaci to `images/portraits/{id}.png`, a wróg z polem `npc` używa portretu tej postaci.

## 6. `story.json`

```json
{
  "start_scene": "arrival_01",
  "player": { "silver": 40, "items": ["ash_travel_seal"], "companions": ["elena"] },
  "flags": {
    "gate_passed_honorable": { "type": "bool" },
    "gate_suspicious": { "type": "bool" },
    "gate_bribed": { "type": "bool" },
    "main_frost_gate_holder": { "type": "enum", "values": ["cedric", "beatrice", "lanterns"] }
  },
  "acts": [
    { "id": "act_0", "title": "The Frost Gate", "summary": "Cross the pass and decide who answers for the murder." }
  ]
}
```

Każda flaga musi być tu zadeklarowana. Flaga `bool` startuje jako `false`, a `enum` jako nieustawiona. Prefiks `main_` mają flagi głównego wątku. Gracz może mieć jednocześnie maks. 2 towarzyszy.

## 7. Sceny: `act_0/scenes/*.json`

```json
{
  "scenes": [
    {
      "id": "frost_gate_checkpoint_01",
      "location": "Frost Gate Crossing",
      "background": "frost_gate_bridge",
      "segments": [
        { "speaker": "narrator", "display_text": "Captain Rowan rests a gloved hand on the hilt of his curved blade. Snow clings to the iron crest on his coat." },
        { "speaker": "captain_rowan", "display_text": "\"Orders from Lord Halden. No steel crosses the bridge tonight, and no stranger crosses it at all.\"" }
      ],
      "banter": [
        { "companion": "elena", "display_text": "\"He's outnumbered if it comes to blows, but the bells on that watchtower aren't for show.\"" }
      ],
      "choices": [
        {
          "id": "c_etiquette",
          "label": "Present the Ash Order travel seal and speak strictly by protocol.",
          "conditions": { "has_item": "ash_travel_seal" },
          "check": { "skill": "etiquette", "dc": 13 },
          "on_success": {
            "set_flags": { "gate_passed_honorable": true },
            "honor_delta": 10,
            "rep_delta": { "house_halden": 10 },
            "approval_delta": { "elena": 5 },
            "xp": 60,
            "next": "courtyard_arrival"
          },
          "on_fail": {
            "set_flags": { "gate_suspicious": true },
            "rep_delta": { "house_halden": -5 },
            "next": "frost_gate_ultimatum"
          }
        },
        {
          "id": "c_duel",
          "label": "Demand right of passage by steel against the captain alone.",
          "conditions": { "min_honor": 10 },
          "effects": {
            "honor_delta": 10,
            "start_combat": "enc_rowan_duel",
            "on_combat_win": "courtyard_arrival_duel_won",
            "on_combat_lose": "capture_cell_01",
            "on_combat_flee": "frost_gate_disgrace"
          }
        },
        {
          "id": "c_bribe",
          "label": "Slip him Salt Guild silver and blame the storm for the delay.",
          "cost": { "silver": 25 },
          "check": { "skill": "deception", "dc": 13 },
          "on_success": {
            "set_flags": { "gate_bribed": true },
            "honor_delta": -10,
            "rep_delta": { "black_lanterns": 5 },
            "approval_delta": { "elena": -10 },
            "xp": 60,
            "next": "courtyard_arrival"
          },
          "on_fail": {
            "set_flags": { "gate_suspicious": true },
            "honor_delta": -10,
            "next": "frost_gate_ultimatum"
          }
        },
        {
          "id": "c_leave",
          "label": "Step back from the gate and look for another way.",
          "effects": { "next": "frost_gate_ultimatum" }
        }
      ]
    }
  ]
}
```

### Segmenty
- **Jeden segment to jeden mówca:** `narrator`, `player` lub ID z `npcs` albo `companions`. Narracja i kwestia nigdy nie są w tym samym segmencie.
- 8–60 słów. Bardzo krótkie kwestie lektor czyta gorzej, a bardzo długie za szybko.
- `display_text` to tekst na ekranie. `tts_text` jest **opcjonalny**: silnik sam usuwa cudzysłowy i stosuje słowniczek. Wpisuj go tylko wtedy, gdy lektor ma przeczytać coś inaczej.
- Głos wynika z postaci. `narrator` używa `narrator_main`, a `player` nie jest czytany.
- Segment i banter mogą mieć `conditions`.

### Scena
- `on_enter`: efekty przy pierwszym wejściu (bez przejścia).
- `rest: true`: leczenie do pełna.
- `background`: ID tła. Kilka scen może dzielić jedno tło.
- 2–5 wyborów. Zwykłe przejście może mieć jeden. **Co najmniej jeden wybór nie ma warunków ani kosztu**, żeby gracz nigdy nie utknął.

### Wybór
- Bez testu: `effects`. Z testem: `check`, `on_success` i `on_fail`.
- `check.dc`: tylko 10, 13, 16, 19. Opcjonalnie `attr` (inny atrybut niż domyślny) i `bonus_flag` (+2, gdy flaga `bool` jest prawdziwa).
- Nazwę testu i procent dopisuje UI. Nie umieszczaj ich w `label`.
- `cost` (`silver`, `items`) jest pobierany zawsze, także przy nieudanym teście. Gdy gracza nie stać, wybór jest zablokowany.
- `once: true`: wybór znika po użyciu. `locked_hint`: tekst zablokowanego wyboru; bez niego wybór jest ukryty.

### Warunki (wszystkie muszą być spełnione)
`flags` (`{"id": wartość}`), `has_item`, `min_silver`, `min_honor`, `max_honor`, `min_rep`, `max_rep` (`{"frakcja": liczba}`), `min_approval`, `max_approval` (`{"towarzysz": liczba}`), `in_party`, `min_skill` (`{"umiejętność": liczba}`), `any_of` (lista warunków, wystarczy jeden).

### Efekty
| Pole | Zakres |
|---|---|
| `set_flags` | zadeklarowane flagi |
| `honor_delta` | -25 do +25 |
| `rep_delta`, `approval_delta` | -20 do +20 na wpis |
| `silver_delta` | -100 do +100 |
| `xp` | 25, 60, 120 |
| `give_items`, `take_items` | listy ID |
| `add_companion`, `remove_companion` | ID |

Każdy wynik wyboru ma **dokładnie jedno** przejście:
- `next`: ID sceny, `@epilogue` albo `@act:{id aktu}` (zaczyna się od `entry_scene` tego aktu; pole wymagane od drugiego aktu),
- `start_combat` razem z `on_combat_win` i `on_combat_lose`, a w pojedynku także `on_combat_flee`.

Każda ważna walka powinna mieć obok drogę bez walki z tą samą wartością `xp`.

## 8. Starcia i epilogi

`act_0/encounters.json`:

```json
{
  "encounters": [
    {
      "id": "enc_rowan_duel",
      "mode": "duel",
      "width": 6,
      "height": 4,
      "background": "frost_gate_bridge",
      "intro": "The guards step back into the falling snow. Only the wind and bare steel remain.",
      "victory": "Rowan lowers his blade, breathing hard, and bows to you before all his men.",
      "defeat": "Your knees strike the ice. The last thing you hear is the bell on the watchtower.",
      "player_spawn": [{ "x": 1, "y": 2 }],
      "enemies": [{ "enemy": "rowan_duelist", "x": 4, "y": 1 }],
      "rewards": { "xp": 120, "items": ["rowan_signet"] }
    },
    {
      "id": "enc_bridge_night",
      "mode": "battle",
      "width": 10,
      "height": 8,
      "intro": "Lanterns swing in the dark. Somewhere ahead a guard calls out, and then the shouting starts.",
      "victory": "The bridge falls silent. Snow is already covering the footprints and the blood.",
      "defeat": "Hands drag you out of the snow, and someone kicks your weapon over the edge.",
      "terrain": [
        { "x": 4, "y": 2, "type": "half_cover" },
        { "x": 5, "y": 5, "type": "full_cover" },
        { "x": 6, "y": 3, "type": "smoke" }
      ],
      "player_spawn": [{ "x": 0, "y": 3 }, { "x": 0, "y": 4 }, { "x": 1, "y": 5 }],
      "enemies": [
        { "enemy": "bridge_guard", "x": 8, "y": 2 },
        { "enemy": "bridge_guard", "x": 8, "y": 5 }
      ],
      "rewards": { "xp": 60 }
    }
  ]
}
```

- `x` rośnie w prawo, `y` w dół, oba od 0. Pola bez wpisu to `open`.
- `battle`: 8×8 lub 10×8, 3 miejsca startowe, 1–6 wrogów. `duel`: 6×4, 1 miejsce, 1 wróg, bez `terrain`. Każdy wybór rozpoczynający pojedynek musi mieć `min_honor` co najmniej 10.
- `terrain.type`: `half_cover`, `full_cover`, `tall_grass`, `smoke`.
- Trudność: łatwe 3 soldierów; średnie elite i 2 soldierów; trudne elite, 2 soldierów i strzelec.

`epilogues.json`: slajdy wyświetlane po kolei. W każdym silnik wybiera pierwszy wariant ze spełnionymi warunkami, a ostatni wariant nie ma warunków.

```json
{
  "slides": [
    {
      "id": "slide_gate",
      "background": "frost_gate_bridge",
      "variants": [
        { "conditions": { "flags": { "main_frost_gate_holder": "beatrice" } }, "display_text": "Lady Beatrice Vance opened the gate at dawn. No one asked what the peace had cost." },
        { "display_text": "Lord Cedric kept his gate, and the snow kept his secrets until spring." }
      ]
    }
  ]
}
```

## 9. Walidator

```bash
python -m app.tools.validate_pack content/campaigns/frost_gate_01
```

To samo działa w GitHub Actions po każdym commicie i będzie działać na ekranie importu w grze. **Błąd** blokuje paczkę. **Ostrzeżenie** nie blokuje.

W trakcie pisania paczki służy `--partial`: brak pliku jest wtedy ostrzeżeniem W105, a nie błędem. Tak działa GitHub Actions.

Najpierw sprawdzana jest struktura (E1xx: JSON, pola i wartości w obrębie jednego pliku, także rozmiary plansz i układ pojedynku). Gdy przejdzie i paczka `world` jest kompletna, sprawdzane są odwołania między plikami, graf i plansze (E2xx i dalej). Ostrzeżenia W102, W202 i W203 nie są jeszcze sprawdzane. Odwołania w paczce `storyline` są sprawdzane razem ze światem: przy imporcie, w Studiu albo poleceniem z `--world content/campaigns/{świat}`.

| Kod | Błąd |
|---|---|
| E1xx | E101 zły JSON, E102 brakujące pole, E103 nieznane pole, E104 zła wartość, E105 brak pliku, E106 nieoczekiwany plik |
| E2xx | odwołanie do nieistniejącej sceny, flagi, postaci, przedmiotu, starcia, frakcji, głosu; powtórzone ID; przedmiot w złym miejscu ekwipunku towarzysza |
| E301 | scena nieosiągalna ze startu |
| E302 | ze sceny nie da się dojść do epilogu |
| E303 | scena bez wyboru dostępnego zawsze (bez warunków, kosztu i `once`) |
| E304 | warunek wymaga flagi lub przedmiotu, którego nie da się wcześniej zdobyć |
| E305 | brak przejścia albo więcej niż jedno |
| E306 | pętla, w której można bez końca zbierać XP, srebro lub reputację |
| E4xx | plansza: pole poza siatką, dwie postacie na jednym polu, start na przeszkodzie, brak drogi do wroga, teren w pojedynku |
| E501 | pojedynek bez `min_honor` co najmniej 10 |

| Kod | Ostrzeżenie |
|---|---|
| W101 | segment poza 8–60 słów |
| W105 | brak pliku w paczce sprawdzanej z `--partial` |
| W102 | brak grafiki; gra pokaże zastępczą |
| W201 | flaga ustawiana, ale nigdzie nieużywana |
| W202 | próg Honoru, reputacji lub Approval wyższy niż suma możliwych premii |
| W203 | mniej niż 2 różne drogi do końca |

Raport jest po angielsku i nadaje się do wklejenia do Gemini:

```text
UNWRITTEN VALIDATION REPORT: frost_gate_01 0.1.0
1 error, 1 warning

E201 act_0/scenes/01_arrival.json > frost_gate_checkpoint_01 > c_etiquette > on_success.next
     Unknown scene "courtyard_arival". Closest match: "courtyard_arrival".
W101 act_0/scenes/01_arrival.json > frost_gate_checkpoint_01 > segments[1]
     3 words. Expected 8 to 60.

Fix only the items above. Return the full corrected file.
```

## 10. Campaign Studio i inne aplikacje

Studio (`/studio.html`) buduje paczkę w trzech krokach: świat, graf historii, dialogi. Historia w istniejącym świecie zaczyna od grafu. Każda odpowiedź modelu przechodzi ten sam walidator, a w kroku dialogów wolno zmienić tylko `location`, `segments`, `banter`, `label` i `locked_hint`. Głosy muszą być z Kokoro. Szkice leżą w `/data/content/drafts/`; do gry trafiają dopiero przez zwykłą instalację paczki. Jeśli ta sama wersja jest już zainstalowana z inną treścią, Studio podnosi trzecią liczbę wersji.

Powiązana aplikacja bierze kontrakt jako JSON Schema: `GET /api/studio/schema` albo `python -m app.tools.export_schema`.
