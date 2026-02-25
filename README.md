# 🗺️ Trip Scrapper

Telegram bot that scrapes Google Maps for business leads — complete with email finder, social media extraction, Excel export, search history, saved searches, scheduled runs, and usage analytics.

[![Python](https://img.shields.io/badge/Python-3.9+-blue?logo=python&logoColor=white)](https://python.org)
[![Telegram](https://img.shields.io/badge/Telegram-Bot%20API-26A5E4?logo=telegram&logoColor=white)](https://t.me/TripScrapperBot)
[![License](https://img.shields.io/badge/License-MIT-green)](LICENSE)

## Features

### 🔍 Google Maps Scraping
- Business name, address, phone, website, rating, reviews
- Business type, hours, GPS coordinates
- Rating & review count filters
- Location radius search
- Automatic deduplication

### 📧 Lead Enrichment
- Email extraction from business websites
- Checks homepage + /contact + /about pages
- Multi-threaded (5x concurrent) for speed
- Junk email filtering

### 🔗 Social Media Scraping
- Facebook, Instagram, Twitter/X, LinkedIn, TikTok, YouTube
- Extracted automatically from business websites

### 💾 Export Options
- **Excel (.xlsx)** — styled headers, color-coded fields, auto-filters, summary sheet
- **CSV** — clean, CRM-ready
- **JSON** — structured data
- **Google Sheets** — sync directly (with service account)

### 📂 Search Management
- Full search history with stats
- Save & re-run favorite searches
- Scheduled automatic runs (hourly/daily/weekly)
- Auto-delivery of results via Telegram

### 📊 Usage Dashboard
- Total searches, leads scraped, emails found
- Export count tracking
- 30-day rolling stats

## Quick Start

```bash
git clone https://github.com/ajadonai/trip-scrapper.git
cd trip-scrapper
pip install -r requirements.txt

export BOT_TOKEN="your-telegram-bot-token"
export SERPAPI_KEY="your-serpapi-key"

python bot.py
```

## Commands

| Command | Description |
|---------|-------------|
| `/start` | Main menu with buttons |
| `/search <query>` | Quick search |
| `/search <query> <limit>` | Search with limit |
| `/history` | Past searches |
| `/saved` | Saved searches |
| `/schedules` | Scheduled runs |
| `/stats` | Usage dashboard |
| `/help` | All commands |

## Architecture

```
trip-scrapper/
├── bot.py          # Telegram bot (UI, handlers, menus)
├── engine.py       # Scraping engine (Maps, emails, socials)
├── exports.py      # Export module (CSV, JSON, Excel, Sheets)
├── database.py     # SQLite (history, saves, schedules, stats)
├── requirements.txt
├── Procfile        # Railway deployment
└── data/           # Auto-created (database, temp files)
```

## Tech Stack

| Component | Technology |
|-----------|------------|
| Language | Python 3.9+ |
| Bot Framework | python-telegram-bot v21 |
| Maps Data | SerpAPI |
| Email/Social | requests + regex + threading |
| Database | SQLite |
| Excel | openpyxl |
| Sheets | gspread |

## Deployment

Deploy on **Railway** for free:
1. Push to GitHub
2. Connect to Railway
3. Set `BOT_TOKEN` and `SERPAPI_KEY` as environment variables
4. Deploy

## Roadmap (v3)

- Credit-based usage limits
- Subscription tiers
- Webhook / API access
- Deeper enrichment (company size, revenue)
- CRM integrations (HubSpot, Salesforce)

## License

MIT — free to use, modify, and distribute.
