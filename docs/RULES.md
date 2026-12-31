# Unwritten: zasady gry

Źródło prawdy dla `app/engine/`. Wzory i progi to pierwsza wersja do strojenia. Liczby mieszkają w `presets.py` i nigdy w treści kampanii.

Wszystkie obliczenia są na liczbach całkowitych. `//` to dzielenie z zaokrągleniem w dół. `d100` i `d20` pochodzą z RNG opisanego w §2.

## 1. Postać

`mod(attr) = attr - 5`, czyli od -4 do +5.

| Atrybut | Do czego służy |
|---|---|
| Might (MGT) | obrażenia i Poise w zwarciu |
| Agility (AGI) | inicjatywa, unik, celność z dystansu, skradanie |
| Focus (FOC) | celność w zwarciu, trafienia krytyczne, percepcja |
| Cunning (CUN) | podstęp, taktyka, trucizny |
| Presence (PRE) | etykieta, perswazja, zastraszanie |
| Resolve (RES) | HP, Poise, opór na strach i truciznę |

**Tworzenie postaci:** atrybuty zaczynają od 5, do rozdania 6 punktów, zakres startowy 3–8 (obniżenie zwraca punkt). Umiejętności: 6 punktów, maks. 3 na start, maks. 6 w grze.

| Wartość | Wzór |
|---|---|
| Max HP | `20 + 2 * RES + 3 * (level - 1)` |
| Max Poise | `8 + RES + poise pancerza` |
| Inicjatywa | `AGI + tactics + 1d6`; remis: wyższe AGI, potem strona gracza, potem ID |

**Domyślne pary w testach:** etiquette, persuasion, intimidation: PRE. deception, tactics: CUN. perception, lore_medicine: FOC. stealth: AGI. Scena może wskazać inną, np. intimidation z MGT.

## 2. Losowość i zapis

Zapis przechowuje `rng_seed` (64 bity, losowany przy nowej grze), wersję silnika oraz ID, wersję i hash paczki.

```python
def roll(seed: int, key: str, sides: int) -> int:
    digest = hashlib.sha256(f"{seed}:{key}".encode()).digest()
    return int.from_bytes(digest[:8], "big") % sides + 1
```

| Rzut | Klucz |
|---|---|
| Test w scenie | `check:{scene_id}:{choice_id}:{visit}` |
| Walka | `combat:{encounter_id}:{attempt}:{n}`; `n` to kolejny rzut w tej walce |

- Ponowne wczytanie przed testem daje ten sam wynik. Wczytywanie do skutku nie działa.
- Nowa próba przegranej walki zwiększa `attempt`, więc nie jest skazana na tę samą porażkę. Wczytanie zapisu w środku walki przywraca `n`.
- AI nie losuje. Seed i lista akcji gracza wystarczą, by odtworzyć walkę w teście.

## 3. Testy poza walką

`1d20 + mod(attr) + skill + premie >= DC`. Naturalne 1 zawsze przegrywa, naturalne 20 zawsze wygrywa.

`szansa % = clamp((21 + mod + skill + premie - DC) * 5, 5, 95)`

Progi: łatwy **10**, średni **13**, trudny **16**, mistrzowski **19**. Innych nie ma.

Premie: towarzysz *Trusted* daje +1 do jednej umiejętności ze swojej karty, status *Renowned* daje +2 do etiquette, a scena może dać +2 za flagę (`bonus_flag`).

Przykład: PRE 7, persuasion 3, DC 13 daje `(21 + 2 + 3 - 13) * 5 = 65%`.

## 4. Reputacja, towarzysze, progresja

**Honor (-100 do +100, start 0)**

| Zakres | Status | Skutek |
|---|---|---|
| od 50 | Renowned | przeciwnik nie może odmówić pojedynku, +2 etiquette, zaufanie szlachty |
| od -20 do 49 | Pragmatic | bez kar |
| do -21 | Oathbreaker | zamknięte część sojuszy i pojedynki; otwarte szantaż, trucizny, czarny rynek |

**Pojedynek honorowy wymaga Honoru co najmniej 10.** To próg dla każdego pojedynku; scena może go podnieść, ale nie obniżyć. Próg 50 dotyczy tylko pełnego statusu Renowned.

**Reputacja frakcji:** osobna dla każdej frakcji z paczki, -100 do +100, start 0.

**Approval towarzysza (-100 do +100)**

| Zakres | Status | Skutek |
|---|---|---|
| do -50 | Hostile | może odejść lub zdradzić |
| -49 do -10 | Wary | chłodny banter |
| -9 do 29 | Neutral | |
| 30 do 69 | Trusted | +1 do umiejętności w dialogach |
| od 70 | Sworn | osobisty sekret i epilog |

**XP:** mała nagroda 25, standardowa 60, duża 120. Ominięcie starcia sprytem lub rozmową daje tyle samo XP co wygrana. Awans z poziomu `L` kosztuje `100 * L` XP, maks. poziom 10.
**Awans:** +2 punkty umiejętności i +3 HP. Na parzystych poziomach dodatkowo +1 atrybut (maks. 10) albo technika. Lista technik jeszcze nie istnieje, więc na razie zawsze atrybut. Punkty rozdaje się w karcie postaci w dowolnej chwili poza walką i można je zachować na później.

**Ekwipunek:** `main_weapon`, `offhand_or_ranged`, `armor`, `talisman`, `consumables` (4 miejsca).

## 5. Tura

- 4 AP na turę. Najwyżej 1 niewykorzystany AP przechodzi dalej, więc maksimum to 5.
- Postać zaczyna walkę w postawie Flow, z pełnym Poise i naładowaną bronią.
- Na początku własnej tury odzyskuje 1 Poise, chyba że jest Staggered.
- Każdy ma 1 reakcję na rundę, odnawianą na początku swojej tury: kontratak albo atak okazyjny.

| Akcja | AP | Skutek |
|---|---|---|
| Move | 1 za pole | tylko góra, dół, lewo, prawo; bez skosów |
| Quick Strike | 2 | +5 do trafienia |
| Heavy Strike | 3 | -5 do trafienia, +60% obrażeń, Poise ×2 |
| Ranged Shot | 2 | wymaga linii strzału |
| Reload | 2 | tylko muszkiet |
| Switch Stance | 1 | raz na turę |
| Use Consumable | 1 | raz na turę |
| Brace | 1 | +5 Poise i -10 do trafienia przeciwko tobie do następnej własnej tury |

Odległość to `|dx| + |dy|`. Zwarcie ma zasięg 1. Włócznia sięga 2 pól w linii prostej, jeśli pole pośrednie nie blokuje strzału.

**Atak okazyjny:** opuszczenie zasięgu broni białej wroga pozwala mu wykonać darmowy Quick Strike jako reakcję. Flow go ignoruje.
**Strefa włócznika:** wejście na pole w zasięgu wrogiego włócznika kosztuje 2 AP zamiast 1.

## 6. Trafienie i obrażenia

```text
celność    = 3*mod(FOC) + 3*bladework      # zwarcie
celność    = 3*mod(AGI) + 3*ranged         # dystans
trafienie% = clamp(65 + celność + broń + akcja + sytuacja - 3*mod(AGI celu), 10, 95)
krytyk%    = clamp(5 + 3*mod(FOC) + sytuacja, 0, 40)
```

| Sytuacja | Trafienie | Krytyk |
|---|---|---|
| cel w High Stance | +15 | |
| cel w Guard Stance, tylko ataki w zwarciu | -20 | |
| cel wykonał Brace | -10 | |
| flanka: sojusznik stoi po przeciwnej stronie celu | +10 | +10 |
| atak z ukrycia (Concealed), raz na turę | +10 | +10 |
| cel na polu half_cover, atak z dystansu | -20 | |
| cel Concealed, atak z dystansu | -30 | |
| half_cover i Concealed razem | -40, nie -50 | |
| strzał z sąsiadującym wrogiem | -20 | |
| każde pole powyżej 4 | -5 | |

```text
bazowe    = los(min, max broni) + mod(MGT)          # dystans: bez MGT
procent   = 100 + suma premii                       # premie się dodają, nie mnożą
obrażenia = max(1, bazowe * procent // 100 - pancerz)
```

Premie: Heavy +60, High Stance +40, krytyk +50, Execution +50, atakujący w Guard Stance -25, kontratak -50. High i Guard działają tylko w zwarciu.

| Broń (`base`) | Obrażenia | Poise | Trafienie | Zasięg |
|---|---|---|---|---|
| `katana` | 6–9 | 3 | 0 | 1 |
| `dagger` | 4–6 | 2 | +10 | 1 |
| `spear` | 5–8 | 3 | 0 | 2 w linii |
| `longbow` | 5–8 | 1 | 0 | 8 |
| `musket` | 9–14 | 5 | 0 | 6, Reload po strzale |

`tier` 0–3 dodaje swoją wartość do obu końców obrażeń.

| Pancerz (`base`) | Redukcja | Max Poise | Pierwsze pole ruchu |
|---|---|---|---|
| `cloth` | 0 | 0 | 1 AP |
| `leather` | 1 | +1 | 1 AP |
| `lamellar` | 2 | +2 | 1 AP |
| `heavy_plate` | 4 | +4 | 2 AP |

## 7. Poise i Stagger

- **Obrażenia Poise przy trafieniu w zwarciu:** `max(1, poise broni + mod(MGT))`, Heavy ×2, High Stance +25%, flanka +2. Dystans: poise broni.
- **Parowanie:** pudło w zwarciu przeciw Guard Stance zabiera atakującemu 2 Poise.
- **Kontratak:** po takim pudle broniący się może zużyć reakcję na cios z -50% obrażeń. Nie zadaje obrażeń Poise i nie wywołuje kolejnego kontrataku.
- **Przy 0 Poise: Staggered.** W następnej własnej turze postać ma o 2 AP mniej. Pierwsze trafienie w nią w zwarciu to Execution Strike (+50% obrażeń). Potem premia znika.
- **Koniec Stagger:** po tej osłabionej turze Poise wraca do maksimum, a postać jest **Steadied**: przez 2 kolejne własne tury nie traci Poise. Dzięki temu nikogo nie da się blokować w kółko.

## 8. Postawy i teren

| Postawa | Zysk | Koszt |
|---|---|---|
| High | +40% obrażeń, +25% Poise | wróg ma +15 do trafienia |
| Guard | wróg w zwarciu ma -20 do trafienia, parowanie i kontratak | -25% własnych obrażeń |
| Flow | 1 darmowe pole ruchu po ataku, brak ataków okazyjnych | brak premii bojowej |

| Teren | Skutek |
|---|---|
| `open` | normalny ruch |
| `half_cover` | można na nim stać; chroni przed strzałami |
| `full_cover` | blokuje ruch i linię strzału |
| `tall_grass` | postać w środku jest Concealed |
| `smoke` | jak wyżej; znika po 2 rundach |

**Linia strzału:** linia Bresenhama między środkami pól, liczona w obie strony. Strzał jest możliwy, gdy choć jedna nie przechodzi przez `full_cover`. Postacie nie blokują strzału.

| Przedmiot (`base`) | Skutek |
|---|---|
| `healing_poultice` | +10 HP sobie lub sąsiadowi |
| `smoke_bomb` | dym 3×3, zasięg 3 |
| `blade_venom` | 3 następne trafienia: test RES celu DC 13, porażka to 3 HP na początku 2 kolejnych tur |
| `firecracker` | zasięg 3, 6 obrażeń Poise w polu 3×3 |

Rzut wymaga linii strzału i odległości do 3. Petarda trafia wszystkich w polu, także swoich. Trucizna działa na 3 kolejne trafienia w zwarciu, a test to `d20 + mod(RES) >= 13`. Dym rzucony leży na wierzchu terenu, więc sumuje się z `half_cover`.

**Pojedynek (`mode: "duel"`):** arena 6×4, 1 na 1, bez osłon, trawy i dymu na starcie. Broń dystansowa, dym, trucizna i petardy są możliwe, ale to oszustwo: -20 Honoru (raz na pojedynek) i flaga `duel_cheated`. Leczenie jest dozwolone. Ucieczka: -25 Honoru i osobne przejście fabularne.

**Po walce:** gracz na 0 HP oznacza przegraną, a przegrana prowadzi do sceny, nie do ekranu końca gry. Towarzysz na 0 HP jest powalony i wraca po walce. Każdy ma potem co najmniej 50% HP. Scena z `"rest": true` leczy do pełna.

## 9. Wrogowie i AI

Wszystkie atrybuty wrogów wynoszą 5. Siłę daje ranga, a styl archetyp.

| Ranga | HP | Poise | Pancerz | Umiejętność broni |
|---|---|---|---|---|
| `minion` | 14 | 10 | 0 | 0 |
| `soldier` | 20 | 12 | 0 | 0 |
| `elite` | 28 | 14 | 1 | 1 |
| `boss` | 40 | 17 | 2 | 2 |

AI sprawdza reguły od góry i wykonuje pierwszą możliwą, aż skończą się AP. Remisy: bliższy cel, niższe HP, potem ID.

- **`swordsman` (katana):** 1) cel Staggered w zasięgu: High Stance i Heavy. 2) HP poniżej 40%: Guard Stance. 3) cel w zasięgu: Quick Strike. 4) idź na pole flankujące, a jeśli go nie ma, do najbliższego wroga.
- **`spearman` (spear):** 1) Guard Stance. 2) cel w linii na 2 polach: Quick Strike. 3) wróg na sąsiednim polu: cofnij się o 1 (raz na turę, tylko tam, skąd dalej sięga), inaczej Quick Strike. 4) idź na pole, z którego włócznia sięga celu, najlepiej z 2 pól i w najwęższym miejscu. 5) Brace.
- **`marksman` (musket lub longbow):** 1) wróg bliżej niż 3 pola: odejdź, ale tak, by zostało AP na strzał. 2) broń pusta i brak wroga w promieniu 3: Reload. 3) stań na `half_cover` z linią strzału. 4) strzelaj w cel z najwyższą szansą trafienia.
- **`shinobi` (dagger):** wybierz wrogiego strzelca, a jeśli go nie ma, cel z najmniejszym pancerzem, dojdź na flankę, Quick Strike. Ma 1 bombę dymną: rzuca ją pod siebie, gdy wrogi strzelec ma na niego linię strzału i nie jest jeszcze ukryty.

Broniący się używa reakcji na kontratak automatycznie, tak samo po obu stronach.

## 10. Sprawdzenie liczb

`python -m tests.sim` rozgrywa starcia z paczki na prawdziwym silniku. Bohaterami steruje prosta polityka (dobij najsłabszego w zasięgu, inaczej ruch jak `swordsman`), bez leczenia, zmiany postaw i gry osłonami, więc człowiek wygrywa częściej. Postać 1. poziomu, 400 walk na starcie:

| Starcie | Wrogowie | Wygrane |
|---|---|---|
| pojedynek z Rowanem | elite swordsman | ok. 85% |
| pojedynek z Marekiem | elite spearman | ok. 85% |
| magazyn | elite muszkieter, 2 soldier spearman | ok. 55% |
| most nocą | elite i 2 soldier spearman, łucznik | ok. 35% |

Przy pierwszych wartościach rang (soldier 24 HP i pancerz 1, elite 32 HP i pancerz 2) te same starcia dawały 67%, 67%, 34% i 14%, dlatego rangi są słabsze. Włócznicy w Guard z zasięgiem 2 są dużo groźniejsi niż w symulacji bez siatki. Progi dalej stroimy na podstawie gry.
