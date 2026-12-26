# Ricochet

Finds MA8 / MA33 setups on the 15-minute and 1-hour charts of Binance Spot's top 15 gainers and sends them to Telegram and the Ricochet Android app.

- **MA33 retest**: MA8 crosses above MA33 after a downtrend, price runs up, comes back and touches MA33.
- **Big pump back at MA33**: after a 50%, 100% or 150% pump, the first time price comes down to MA33. Coins stay tracked for 7 days after leaving the top 15.

Coins outside the top 15 that make the same retest are listed under **Early** and send one alert at the touch (1-hour only). On 15 minutes, Telegram sends the touch only.

Each setup has two stages: touching MA33, then bounce confirmed (a candle closes green, back above MA33).

| Part | Where |
|---|---|
| Rules | `scanner/rules.py`, copied in `docs/rules.js` for the Futures tab |
| Scanner (every 15 minutes) and Telegram | `scanner/scan.py`, run by `.github/workflows/scan.yml` |
| App screens (GitHub Pages) | `docs/` |
| Latest setups | `setups.json` on the `data` branch |
| Android app | `android/`, built by `tools/build_apk.sh` into `docs/Ricochet.apk` |

Telegram needs two repository secrets: `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`. Optional `TELEGRAM_CHAT_ID_15M` sends 15-minute alerts to a second chat, so it can have its own tone. The **Telegram test** workflow sends one sample.

Not financial advice. In a 200-day test about half of these setups reached the first target before the stop.

## Bitcoin daily

`btc/` builds a short-term BTC report (technical, fundamental, levels, a TradingView chart and a levels chart) and sends it to the same Telegram chat every day at 7:47 AM IST. Run the **Bitcoin daily** workflow to send one now.
