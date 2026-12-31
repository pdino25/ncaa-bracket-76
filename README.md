# 2027 NCAA 76-Team Bracketology (Live RPI)

Interactive 76-team NCAA Men's Basketball Tournament bracket automatically refreshed from [WarrenNolan.com 2027 D1 RPI rankings](https://www.warrennolan.com/mens-college-basketball/d1/2027/rpi/rankings) every morning at **9:00 AM ET**.

## Official 2027 76-Team Format Implemented
- **Field**: **76 teams** — **32 conference automatic qualifiers (AQs)** (highest RPI in each D1 conference) + **44 at-large bids**.
- **Opening Round ("First Twelve" — 12 games, 24 teams → 12 winners)**:
  - **6 Auto-Qualifier play-ins**: the **12 lowest-seeded AQs** (4 games at `#16` + 2 games at `#15` facing the top two `#2` seeds).
  - **6 At-Large play-ins**: the **12 lowest-seeded at-large teams** (4 games at `#12` + 2 games at `#11` facing the top two `#6` seeds).
  - Matchups use adjacent seed-list pairing per NCAA.org (e.g., 75 vs 76).
- **52 Round of 64 Byes**: top 20 AQs + top 32 at-large teams.
- **Secondary Toggle**: `Pure Top 76 RPI` mode compares a straight top-76 seeding with Opening Round play-ins on seed lines 14–16.

## Running & Scheduling Daily Updates
Manual refresh (zero external Python dependencies):
```bash
python3 scripts/update_rpi.py
```

Outputs updated on every run:
- `data/latest.json` — all 365 D1 teams, resume stats (SOS, Q1–Q4, splits), conference data, snapshot history, and diffs
- `data/snapshots/YYYY-MM-DD.json` — daily snapshot archive
- `web/index.html` — self-contained interactive bracket website

### Daily 9:00 AM ET Automation
- **GitHub Actions (recommended for hosting on GitHub Pages)**: `.github/workflows/daily-rpi-update.yml` runs at `13:00` and `14:00 UTC` and checks `TZ=America/New_York` hour == `09` so it stays locked to **9:00 AM ET** across EST/EDT.
- **Local cron**: run `chmod +x scripts/install_cron.sh && ./scripts/install_cron.sh`.
