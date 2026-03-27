# Weather-Aware Order Delay Checker

Checks live weather for each order's delivery city and flags potential delays using the OpenWeatherMap API. Delayed orders get a personalized AI-written apology message via the Anthropic Claude API.

---

## Setup

### 1. Install dependencies
```bash
pip install -r requirements.txt
```

### 2. Configure API Keys
```bash
cp .env.example .env
```
Then open `.env` and fill in your keys:
```
OPENWEATHER_API_KEY=<your key from openweathermap.org>
ANTHROPIC_API_KEY=<your key from console.anthropic.com>
```
> ⚠️ Never commit `.env` to Git. It's in `.gitignore`.

### 3. Run
```bash
python main.py
```

---

## How It Works

| Step | What happens |
|------|-------------|
| Load | Reads `orders.json` |
| Fetch | Calls OpenWeatherMap for **all cities concurrently** via `asyncio.gather` |
| Evaluate | If weather `main` is `Rain`, `Snow`, or `Extreme` → status set to `Delayed` |
| Apologize | Claude generates a personalized apology message for each delayed order |
| Error-safe | `InvalidCity123` is logged as an error; other orders still process normally |
| Save | Updated statuses written back to `orders.json` |

---

## Project Structure
```
weather-orders/
├── main.py           # Main script
├── orders.json       # Order data (updated in-place after run)
├── requirements.txt  # Python dependencies
├── .env.example      # Template for secrets
├── .env              # Your secrets (git-ignored)
├── AI_LOG.md         # Prompts used during development
└── README.md         # This file
```

---

## Example Output

```
════════════════════════════════════════════════════════════
  DELIVERY STATUS REPORT
════════════════════════════════════════════════════════════

  Order #1001 — Alice Smith (New York)
  Status  : DELAYED
  Weather : Rain (heavy intensity rain)
  Message : Hi Alice, your order to New York is delayed due to heavy rain. We appreciate your patience!

  Order #1002 — Bob Jones (Mumbai)
  Status  : ON TIME
  Weather : Haze

  Order #1003 — Charlie Green (London)
  Status  : DELAYED
  Weather : Rain (light rain)
  Message : Hi Charlie, your order to London is delayed due to light rain — we're sorry for the inconvenience!

  Order #1004 — InvalidCity123 (InvalidCity123)
  Status  : ERROR - HTTP 404: city not found
════════════════════════════════════════════════════════════
```

---

## Getting a Free OpenWeatherMap API Key

1. Sign up at [openweathermap.org](https://openweathermap.org/api)
2. Go to **API Keys** in your account dashboard
3. Copy the default key (or create a new one)
4. Note: new keys can take ~10 minutes to activate