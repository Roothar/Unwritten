# Unwritten

Tekstowe cRPG z lektorem i taktyczną walką 2D, uruchamiane na własnym serwerze. Plan: [docs/PROJECT_PLAN.md](docs/PROJECT_PLAN.md), stan prac: [docs/STATUS.md](docs/STATUS.md).

## Uruchomienie na Unraidzie

Wklej cały blok do terminalu Unraida. Ten sam blok służy do pierwszej instalacji i do każdej aktualizacji. Nie wymaga `git` ani wtyczki Compose.

```bash
mkdir -p /mnt/user/appdata/unwritten/source &&
cd /mnt/user/appdata/unwritten/source &&
curl -fsSL https://github.com/Roothar/Unwritten/archive/refs/heads/main.tar.gz | tar xz --strip-components=1 &&
docker build -t unwritten . &&
{
  docker rm -f unwritten 2>/dev/null
  docker run -d --name unwritten --restart unless-stopped -p 8502:8000 \
    -v /mnt/user/appdata/unwritten/content:/data/content \
    -v /mnt/user/appdata/unwritten/saves:/data/saves \
    -v /mnt/user/appdata/unwritten/audio_cache:/data/audio_cache \
    -v /mnt/user/appdata/unwritten/images:/data/images \
    unwritten
}
```

Przy aktualizacji stary kontener jest usuwany dopiero po udanym zbudowaniu nowego obrazu. Zapisy zostają w `/mnt/user/appdata/unwritten/saves`.

Obraz ma ok. 1,2 GB, bo zawiera model lektora, więc pierwsza budowa trwa dłużej. Lektora włącza przycisk „Read aloud” w grze. Jeśli tablet nie odtwarza OGG (iPad przed iPadOS 18.4), dodaj do `docker run` opcję `-e AUDIO_FORMAT=mp3`.

Gra jest pod adresem `http://ADRES_SERWERA:8502`. Nie ma logowania, więc nie wystawiaj portu do internetu.

Kampania „The Frost Gate” jest w obrazie, więc od razu można zacząć nową grę. Własne paczki (`.unwritten` lub `.zip`) importuje się na ekranie startowym, w sekcji „Campaigns”. Można tam też każdą kampanię wyeksportować, a zaimportowaną usunąć. Nowa wersja paczki musi mieć wyższy `version` w `manifest.json`.

## Praca lokalna

```bash
pip install -r requirements-dev.txt
python -m pytest
uvicorn app.main:app --reload   # lektor działa, gdy w models/ leżą pliki z Dockerfile
python -m app.tools.validate_pack --partial content/campaigns/frost_gate_01
```
