"""
Weather-Aware Order Delay Checker
Assignment 2 - Parallel API fetching with AI-generated apology messages
"""

import asyncio
import json
import logging
import os
import aiohttp
import anthropic
import sys
from dotenv import load_dotenv

sys.stdout.reconfigure(encoding='utf-8')
# ── Setup ──────────────────────────────────────────────────────────────────────
load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

OPENWEATHER_API_KEY = os.getenv("OPENWEATHER_API_KEY")
ANTHROPIC_API_KEY   = os.getenv("ANTHROPIC_API_KEY")
print("Weather API Key:", OPENWEATHER_API_KEY)

DELAY_CONDITIONS = {"Rain", "Snow", "Extreme"}
WEATHER_API_URL  = "https://api.openweathermap.org/data/2.5/weather"

# ── Weather Fetching ───────────────────────────────────────────────────────────

async def fetch_weather(session: aiohttp.ClientSession, order: dict) -> dict:
    """
    Fetch current weather for the city in a single order.
    Returns enriched order dict with 'weather_main' and 'weather_desc' keys,
    or 'fetch_error' on failure.
    """
    city = order["city"]
    params = {"q": city, "appid": OPENWEATHER_API_KEY, "units": "metric"}

    try:
        async with session.get(WEATHER_API_URL, params=params, timeout=aiohttp.ClientTimeout(total=10)) as resp:
            if resp.status == 200:
                data = await resp.json()
                weather_main = data["weather"][0]["main"]   # e.g. "Rain"
                weather_desc = data["weather"][0]["description"]  # e.g. "heavy intensity rain"
                logger.info(f"[{city}] Weather: {weather_main} ({weather_desc})")
                return {**order, "weather_main": weather_main, "weather_desc": weather_desc}
            else:
                error_msg = (await resp.json()).get("message", "Unknown error")
                logger.error(f"[{city}] API error {resp.status}: {error_msg}")
                return {**order, "fetch_error": f"HTTP {resp.status}: {error_msg}"}

    except asyncio.TimeoutError:
        logger.error(f"[{city}] Request timed out.")
        return {**order, "fetch_error": "Request timed out"}
    except Exception as exc:
        logger.error(f"[{city}] Unexpected error: {exc}")
        return {**order, "fetch_error": str(exc)}


async def fetch_all_weather(orders: list[dict]) -> list[dict]:
    """Trigger all weather fetches CONCURRENTLY using asyncio.gather."""
    async with aiohttp.ClientSession() as session:
        tasks = [fetch_weather(session, order) for order in orders]
        results = await asyncio.gather(*tasks)   # <-- concurrent, not sequential
    return list(results)

# ── AI Apology Generator ───────────────────────────────────────────────────────

def generate_apology(order: dict) -> str:
    """
    Use the Anthropic API to write a personalized Weather-Aware Apology message.
    Falls back to a template string if the API call fails.
    """
    customer  = order["customer"].split()[0]   # first name
    city      = order["city"]
    condition = order.get("weather_desc", order.get("weather_main", "severe weather"))

    prompt = (
        f"Write a short, warm, and professional apology message to a customer named {customer} "
        f"whose delivery to {city} has been delayed because of {condition}. "
        f"Keep it to 1-2 sentences. Start with 'Hi {customer},'."
    )

    try:
        client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
        message = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=150,
            messages=[{"role": "user", "content": prompt}],
        )
        return message.content[0].text.strip()
    except Exception as exc:
        logger.warning(f"AI apology generation failed for {customer}: {exc}. Using fallback.")
        return (
            f"Hi {customer}, your order to {city} is delayed due to {condition}. "
            "We appreciate your patience!"
        )

# ── Core Logic ─────────────────────────────────────────────────────────────────

def apply_delay_logic(orders_with_weather: list[dict]) -> tuple[list[dict], list[dict]]:
    """
    Golden Flow:
      - Rain / Snow / Extreme  →  status = 'Delayed'  +  AI apology
      - fetch error            →  status = 'Error'     +  log message
      - otherwise              →  status unchanged     (stays 'Pending' / 'Delivered' etc.)

    Returns (updated_orders_for_json, apology_log).
    """
    clean_orders = []   # what we'll write back to orders.json
    apology_log  = []   # human-readable summary

    for order in orders_with_weather:
        # ── Error case ──
        if "fetch_error" in order:
            logger.warning(
                f"Skipping delay logic for order {order['order_id']} "
                f"({order['city']}): {order['fetch_error']}"
            )
            clean = {k: v for k, v in order.items() if k not in ("fetch_error",)}
            clean["status"] = "Error"
            clean_orders.append(clean)
            apology_log.append({
                "order_id": order["order_id"],
                "customer": order["customer"],
                "city": order["city"],
                "result": f"ERROR - {order['fetch_error']}",
            })
            continue

        weather_main = order.get("weather_main", "")

        if weather_main in DELAY_CONDITIONS:
            order["status"] = "Delayed"
            apology_message = generate_apology(order)
            logger.info(f"[{order['city']}] Order {order['order_id']} → DELAYED")
            logger.info(f"  ✉  {apology_message}")
            apology_log.append({
                "order_id":  order["order_id"],
                "customer":  order["customer"],
                "city":      order["city"],
                "weather":   f"{weather_main} ({order.get('weather_desc', '')})",
                "result":    "DELAYED",
                "apology":   apology_message,
            })
        else:
            logger.info(
                f"[{order['city']}] Order {order['order_id']} → No delay "
                f"(weather: {weather_main})"
            )
            apology_log.append({
                "order_id": order["order_id"],
                "customer": order["customer"],
                "city":     order["city"],
                "weather":  weather_main,
                "result":   "ON TIME",
            })

        # Strip internal weather keys before saving
        clean = {k: v for k, v in order.items()
                 if k not in ("weather_main", "weather_desc", "fetch_error")}
        clean_orders.append(clean)

    return clean_orders, apology_log

# ── Entry Point ────────────────────────────────────────────────────────────────

async def main():
    logger.info("=== Weather-Aware Order Processor Started ===")

    # 1. Load orders
    with open("orders.json", "r") as f:
        orders = json.load(f)
    logger.info(f"Loaded {len(orders)} orders.")

    # 2. Fetch weather CONCURRENTLY
    logger.info("Fetching weather for all cities concurrently …")
    orders_with_weather = await fetch_all_weather(orders)

    # 3. Apply delay logic + generate apologies
    updated_orders, apology_log = apply_delay_logic(orders_with_weather)

    # 4. Save updated orders.json
    with open("orders.json", "w") as f:
        json.dump(updated_orders, f, indent=2)
    logger.info("orders.json updated ✓")

    # 5. Print apology / summary log
    print("\n" + "═" * 60)
    print("  DELIVERY STATUS REPORT")
    print("═" * 60)
    for entry in apology_log:
        print(f"\n  Order #{entry['order_id']} — {entry['customer']} ({entry['city']})")
        print(f"  Status  : {entry['result']}")
        if "weather" in entry:
            print(f"  Weather : {entry['weather']}")
        if "apology" in entry:
            print(f"  Message : {entry['apology']}")
    print("\n" + "═" * 60)

    logger.info("=== Processing Complete ===")


if __name__ == "__main__":
    asyncio.run(main())