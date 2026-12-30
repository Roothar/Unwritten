# Unwritten

Tekstowe cRPG z lektorem i taktyczną walką 2D, uruchamiane na własnym serwerze. Plan: [docs/PROJECT_PLAN.md](docs/PROJECT_PLAN.md), stan prac: [docs/STATUS.md](docs/STATUS.md).

## Uruchomienie na Unraidzie

W terminalu Unraida:

```bash
git clone -b main https://github.com/Roothar/Unwritten.git /mnt/user/appdata/unwritten/source
cd /mnt/user/appdata/unwritten/source
docker compose up -d --build
```

`docker compose` wymaga wtyczki **Compose Manager** z Community Applications. Bez niej:

```bash
docker build -t unwritten .
docker run -d --name unwritten --restart unless-stopped -p 8085:8000 \
  -v /mnt/user/appdata/unwritten/content:/data/content \
  -v /mnt/user/appdata/unwritten/saves:/data/saves \
  -v /mnt/user/appdata/unwritten/audio_cache:/data/audio_cache \
  -v /mnt/user/appdata/unwritten/images:/data/images \
  unwritten
```

Gra jest pod adresem `http://ADRES_SERWERA:8085`. Nie ma logowania, więc nie wystawiaj portu do internetu.

## Praca lokalna

```bash
pip install -r requirements-dev.txt
python -m pytest
uvicorn app.main:app --reload
python -m app.tools.validate_pack --partial content/campaigns/frost_gate_01
```
