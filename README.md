# Fon Takip

**Look-through risk monitoring for Turkish mutual funds (TEFAS).**

[Türkçe README](README.tr.md)

Fon Takip watches a set of Turkish mutual funds and answers one question that
fund platforms don't: *once you add up every fund you hold, how much of your
total capital is actually sitting in a single stock?*

Many Turkish fund families hold heavily overlapping positions, so a portfolio
of four or five different funds can quietly turn into a concentrated bet on a
handful of stocks. Fon Takip reads each fund's monthly portfolio disclosure,
multiplies the holdings by your own position sizes and warns you when a
threshold you chose is crossed.

> **Not investment advice.** This is a watcher that alerts you on thresholds
> you set yourself. It does not tell you what to buy or sell.

<p>
  <img src="ios/demo/native.png" width="220" alt="iOS app: summary screen">
  <img src="ios/demo/kap.png" width="220" alt="iOS app: KAP holdings">
  <img src="ios/demo/nakit.png" width="220" alt="iOS app: cash flow">
</p>

## What it does

- **Look-through exposure.** Downloads the monthly KAP portfolio reports
  (PDF), extracts each fund's stock weights and combines them with your own
  position sizes to show your real exposure per stock.
- **Concentration alerts.** Flags a fund that puts too much into one stock, or
  into a "core cluster" of related stocks that tend to move together.
- **Outflow signal.** Tracks the number of fund units outstanding from TEFAS.
  A fund's size can grow while its price falls, but a falling unit count
  means investors are leaving. This is often the earliest visible sign of a
  run on a fund concentrated in illiquid stocks.
- **Drawdown and risk summary.** Drawdown from peak, recovery needed to break
  even, and other figures computed from TEFAS price series.
- **Regulatory scan.** Searches the weekly Capital Markets Board (SPK) bulletins
  for the companies and fund managers you follow (trading bans, fines,
  related-party issues).
- **What-if scenarios.** "What would my exposure be if I put 5% of my capital
  into THF?" Answered before you move any money.
- **Daily commentary (optional).** Writes a plain-language daily summary of
  the tracked funds using an LLM via OpenRouter; falls back to a numeric
  summary when no key is set.
- **Alerts without noise.** Telegram notifications, with a state file
  (`.durum.json`) so the same alert isn't re-sent unless the value changes
  meaningfully. Missing or broken data raises its own alert instead of
  silently looking "safe".

## Components

| Part | What it is |
|---|---|
| `fon_takip.py` | CLI: report, rule checks, scenarios, data refresh |
| `panel.py` + `templates/` | Flask web panel (mobile-friendly, API-key protected) |
| `ios/` | SwiftUI iPhone app and home-screen widget that read the panel's API |
| `deploy/` | systemd units and scripts for running it on a small Linux server, optional Cloudflare tunnel |
| `tests/` | pytest suite for the parsers, rules and panel auth |

## Quick start

Requires Python 3.9 or newer.

```bash
git clone https://github.com/tncrtnc/fon-takip.git
cd fon-takip
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

python -m pytest tests/ -q
```

Copy `.env.example` to `.env` and fill in what you need. Everything is
optional: without a Telegram token, alerts are printed to the console.

```bash
cp .env.example .env
```

| Variable | Used for |
|---|---|
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | Alert delivery |
| `PANEL_API_KEY` | Protects the web panel and the iOS app's API access |
| `PANEL_HOST`, `PANEL_PORT` | Panel bind address (default `0.0.0.0:5052`) |
| `OPENROUTER_API_KEY` | Optional daily LLM commentary |
| `CLOUDFLARE_TUNNEL_TOKEN` | Optional remote access to the panel |

## Configuration

Everything lives in `config.yaml`:

- `izlenen_fonlar`: the funds to watch (TEFAS codes). Include funds you don't
  own yet, to see how they behave before you buy.
- `portfoy.pozisyonlar`: **your** positions, as a percentage of total capital.
  The values shipped in the repo are examples. Update `son_guncelleme` when
  you change them; you get a warning if they are more than 60 days old.
- `cekirdek_kume`: stocks you consider a single correlated risk.
- `esikler`: alert thresholds.

| Threshold | Default | Meaning |
|---|---|---|
| `tek_hisse_agirligi` | 20% | A single stock's weight inside one fund |
| `kume_agirligi` | 40% | The core cluster's combined weight inside one fund |
| `tek_hisse_maruziyeti` | 4% | **A single stock's share of your total capital** (the important one) |
| `cikis_gun` / `cikis_yuzde` | 3 days / 1.5% | Drop in units outstanding |
| `drawdown_yuzde` | 15% | Fund price drawdown from its peak |

## Commands

```bash
python fon_takip.py rapor             # status summary on screen
python fon_takip.py kontrol           # run the rules, send new alerts
python fon_takip.py senaryo THF=5     # what-if: add 5% of capital to THF
python fon_takip.py spk               # SPK bulletin scan only
python fon_takip.py gunluk            # quick refresh: last 28 days + stock prices
python fon_takip.py yenile            # full 1-year TEFAS refresh (slow)
python fon_takip.py yorum             # daily commentary

python panel.py                       # start the web panel
```

To run it on a schedule on Linux, see `deploy/setup-ubuntu.sh` and
[KURULUM.md](KURULUM.md) (Turkish). The iPhone app is built with Xcode from
`ios/FonTakip.xcodeproj`; see [ios/README.md](ios/README.md).

## Data sources and caveats

- **Portfolio reports** are monthly and published after the month ends, so
  concentration alerts can lag by up to a month. TEFAS-based signals (units
  outstanding, drawdown) are daily and react faster.
- PDFs are fetched from a third-party mirror of KAP attachments, with KAP
  itself as a fallback. If the URL scheme changes, update `RAPOR_URL` in
  `fon_takip.py`; the parser stays the same.
- Weights use the share of total fund value (the figure TEFAS and fund
  bulletins show). A stock that appears on several lines is summed per
  ticker. The parser tests use excerpts from real reports, including their
  awkward line breaks and group-total rows. Totals were checked by hand
  against each report's group total, and weights against TEFAS.
- Some funds are not traded on TEFAS; their TEFAS queries may come back
  empty while the portfolio-report side keeps working.
- Turkish data sources change formats without notice. If something looks
  off, check the source before trusting the alert.

## Status

A personal tool, recently open-sourced. The code, comments and most docs
are in Turkish. Contributions, especially to make setup less tied to one home
server, are welcome.
