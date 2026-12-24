# Ricochet

Finds MA8 / MA33 setups on the 1-hour chart of Binance Spot's top 15 gainers and sends them to Telegram and the Ricochet Android app.

- **MA33 retest**: MA8 crosses above MA33 after a downtrend, price runs up, comes back and touches MA33.
- **Big pump back at MA33**: after a 50%, 100% or 150% pump, the first time price comes down to MA33. Coins stay tracked for 7 days after leaving the top 15.

Coins outside the top 15 that make the same retest are listed under **Early** and send one alert at the touch.

Each setup has two stages: touching MA33, then bounce confirmed (an hourly candle closes green, back above MA33).

| Part | Where |
|---|---|
| Rules | `scanner/rules.py`, copied in `docs/rules.js` for the Futures tab |
| Hourly scanner and Telegram | `scanner/scan.py`, run by `.github/workflows/scan.yml` |
| App screens (GitHub Pages) | `docs/` |
| Latest setups | `setups.json` on the `data` branch |
| Android app | `android/`, built by `tools/build_apk.sh` into `docs/Ricochet.apk` |

Telegram needs two repository secrets: `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`. The **Telegram test** workflow sends one sample.

Not financial advice. In a 200-day test about half of these setups reached the first target before the stop.
