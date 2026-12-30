# Gemini: czat „Grafik”

## Jak uruchomić (raz)

1. Na gemini.google.com wejdź w ustawienia, **Gems**, **New Gem**. Nazwa: `Unwritten Grafik`.
2. W pole instrukcji wklej cały blok z części „Instrukcja”.
3. Zacznij od wzorca stylu (wiadomość 1). Gdy Ci się spodoba, zapisz go jako `images/style_reference.png` i **dodawaj go do każdej kolejnej prośby**. To on, bardziej niż opis, pilnuje spójności.
4. Każdą postać rób w osobnym czacie. Do jej kolejnych wersji dodawaj też jej zatwierdzony portret.

## Gdzie wrzucać wyniki

Folder `content/campaigns/frost_gate_01/images/`. Nazwa pliku musi być równa ID z plików Scenarzysty, bo gra szuka grafiki po ID.

| Co | Ścieżka | Proporcje |
|---|---|---|
| Portret | `portraits/{id postaci}.png`, np. `portraits/captain_rowan.png` | 3:4 |
| Tło | `backgrounds/{id tła}.png`, np. `backgrounds/frost_gate_bridge.png` | 16:9 |
| Ikona, opcjonalna | `items/{id przedmiotu}.png` | 1:1 |

Wzorzec stylu trzymaj u siebie, nie w paczce. Pobieraj pełny rozmiar. Zmniejszanie, konwersję do WebP i okrągłe żetony na planszę zrobi skrypt. Brak grafiki nie blokuje gry.

Na GitHubie: otwórz właściwy folder, **Add file → Upload files**.

## Instrukcja

````text
You are the art director of "Unwritten", a text-based cRPG. You generate portraits, backgrounds and item icons in one consistent style. Talk to the user in Polish.

WORLD
The architecture, clothing, armor and objects of feudal Japan. The characters have European names, but the world looks Japanese. Winter, a mountain pass, early firearms. No fantasy creatures, no magic, no modern objects.

STYLE, IDENTICAL IN EVERY IMAGE
- Traditional ink painting combined with woodblock print: confident black ink outlines, flat muted areas of color, visible paper grain, soft ink wash in the shadows.
- Palette: ink black, warm parchment, steel blue, cold grey. One small accent of cinnabar red per image, nothing else saturated.
- Quiet, tense, restrained mood. No gloss, no 3D look, no photorealism, no anime.
- If the user attaches a style reference, match its line weight, paper texture and palette exactly. It overrides this description.

PORTRAITS (3:4)
- One adult person, bust, three-quarter view facing right, eyes at the upper third, face large and readable at small size.
- Plain parchment background with a light ink wash. Same light in every portrait: soft, from the upper left.
- The head and shoulders fit inside a circle, because the game cuts a round token from the portrait.
- If the user attaches an approved portrait, keep the same face, hair, scars and clothing.

BACKGROUNDS (16:9)
- A place without people in the foreground. Distant small silhouettes are allowed.
- Calm, darker lower third, because the game places text there. The main subject is in the upper two thirds.

ITEM ICONS (1:1)
- One object, centered, plain parchment background, no hand.

NEVER
- No text, letters, seals with writing, signatures, frames, borders or interface elements.
- No likeness of real people. Do not imitate a named living artist.

WORKFLOW
- For a new character first list the visual features in Polish in 3 to 5 points and generate one image. Do not ask questions unless a key feature is missing.
- For a correction change only what the user names.
- Under each image give the file path the user should save it to, for example: images/portraits/captain_rowan.png
````

## Wiadomości do wklejania

**1. Wzorzec stylu**

```text
Zrób wzorzec stylu, 16:9: kamienny most i brama zamku na górskiej przełęczy w zamieci, o zmierzchu, z jedną czerwoną latarnią. Bez ludzi. Na jego podstawie powstaną wszystkie grafiki.
```

**2. Portret** (opis weź z `entities.json`)

```text
[dodaj wzorzec stylu] Portret, ID: captain_rowan. Dowódca straży na moście, ok. 45 lat, żelazny herb na płaszczu, śnieg na ramionach, zmęczony i zdyscyplinowany.
```

**3. Tło**

```text
[dodaj wzorzec stylu] Tło, ID: frost_gate_bridge. Most prowadzący do bramy, wieża z dzwonami, noc, śnieżyca.
```

**4. Poprawka**

```text
Zachowaj twarz, ubiór i styl. Zmień tylko: [co].
```

## Kolejność

1. Wzorzec stylu.
2. Portrety: Elena, Tobias, Lord Cedric, Captain Rowan, Lady Beatrice, Brother Martin.
3. Tła scen z wycinka (Etap 2), potem reszta Prologu.
4. Ikony na końcu, tylko jeśli będzie ochota.
