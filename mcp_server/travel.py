"""Deterministic travel logic + data access. The LLM reasons over these results, it never invents them."""
from __future__ import annotations

import json
import math
import os
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path

import httpx

DATA_DIR = Path(os.getenv("DATA_DIR", "./data"))
EEA = {"AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "GR", "HU", "IE", "IT", "LV", "LT",
       "LU", "MT", "NL", "PL", "PT", "RO", "SK", "SI", "ES", "SE", "IS", "NO", "CH"}
EXTRAORDINARY = {"weather", "atc", "security", "political"}   # generally exempt from EU261 compensation
UNCERTAIN = {"strike"}                                         # depends on whose staff: needs manual check


def _json(name: str) -> dict | list:
    p = DATA_DIR / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def haversine_km(lat1, lon1, lat2, lon2) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 6371.0 * 2 * math.asin(math.sqrt(a))


def get_trip(trip_id: str) -> dict:
    trip = _json("trips.json").get(trip_id)
    if not trip:
        raise ValueError(f"unknown trip_id {trip_id}")
    return {"trip_id": trip_id, **trip}


# ---------- passenger rights (informational estimates) ----------
def eu261(leg: dict, distance_km: float, arrival_delay_min: int, cancelled: bool, cause: str, notice_days: int) -> dict:
    dep_c, arr_c = leg["origin"]["country"], leg["destination"]["country"]
    intra_eu = dep_c in EEA and arr_c in EEA
    applicable = dep_c in EEA or (arr_c in EEA and leg.get("carrier_country") in EEA)
    if distance_km <= 1500:
        amount, care_h = 250, 2
    elif distance_km <= 3500 or intra_eu:
        amount, care_h = 400, 3
    else:
        amount, care_h = 600, 4
    qualifies = (cancelled and notice_days < 14) or arrival_delay_min >= 180
    if not applicable:
        eligible, reason = "no", "EU261 does not appear to apply (route/carrier outside scope)."
    elif not qualifies:
        eligible, reason = "no", "Arrival delay under 3h and no short-notice cancellation."
    elif cause in EXTRAORDINARY:
        eligible, reason = "unlikely", f"Cause '{cause}' is typically an extraordinary circumstance (no compensation)."
    elif cause in UNCERTAIN:
        eligible, reason = "uncertain", "Strike: depends on whether it involves the carrier's own staff."
    else:
        eligible, reason = "yes", "Qualifying delay/cancellation with no extraordinary cause declared."
    return {"regime": "EU261", "applicable": applicable, "eligible": eligible,
            "amount_eur": amount if eligible in {"yes", "uncertain"} else 0,
            "care_after_hours": care_h, "care_due_now": arrival_delay_min >= care_h * 60 or cancelled,
            "reason": reason, "note": "Informational estimate — verify with the carrier / official text."}


def rail_rights(leg: dict, delay_min: int, cancelled: bool) -> dict:
    pct = 0.5 if delay_min >= 120 else 0.25 if delay_min >= 60 else 0.0
    price = leg.get("price_eur") or 0
    return {"regime": "EU rail rights", "applicable": leg["origin"]["country"] in EEA,
            "refund_percent": int(pct * 100), "amount_eur": round(price * pct, 2),
            "cancelled_right": "Refund or re-routing at the earliest opportunity" if cancelled else None,
            "note": "Informational estimate — check operator conditions."}


def assess(trip_id: str, leg_id: str, delay_minutes: int = 0, cancelled: bool = False,
           cause: str = "unknown", notice_days: int = 0) -> dict:
    trip = get_trip(trip_id)
    legs = trip["legs"]
    idx = next((i for i, l in enumerate(legs) if l["id"] == leg_id), None)
    if idx is None:
        raise ValueError(f"unknown leg_id {leg_id}")
    leg = legs[idx]
    o, d = leg["origin"], leg["destination"]
    dist = round(haversine_km(o["lat"], o["lon"], d["lat"], d["lon"]))
    delay_minutes = max(0, int(delay_minutes))

    new_arrival = None if cancelled else datetime.fromisoformat(leg["arrives"]) + timedelta(minutes=delay_minutes)
    nxt = legs[idx + 1] if idx + 1 < len(legs) else None
    buffer_min, missed = None, False
    if nxt:
        if cancelled:
            missed = True
        else:
            buffer_min = int((datetime.fromisoformat(nxt["departs"]) - new_arrival).total_seconds() // 60)
            missed = buffer_min < leg.get("min_connection_min", 60)

    severity = "critical" if (cancelled or missed) else "warning" if delay_minutes >= 45 else "info"
    rights = eu261(leg, dist, delay_minutes, cancelled, cause.lower(), notice_days) if leg["mode"] == "flight" \
        else rail_rights(leg, delay_minutes, cancelled)
    return {
        "leg": {"id": leg_id, "mode": leg["mode"], "code": leg["code"], "route": f"{o['city']} → {d['city']}"},
        "distance_km": dist, "delay_minutes": delay_minutes, "cancelled": cancelled,
        "new_arrival": new_arrival.isoformat() if new_arrival else None,
        "next_leg": {"id": nxt["id"], "code": nxt["code"], "departs": nxt["departs"], "buffer_minutes": buffer_min,
                     "min_connection_minutes": leg.get("min_connection_min", 60)} if nxt else None,
        "missed_connection": missed, "severity": severity, "rights": rights,
        "hotel": trip.get("hotel"),
    }


# ---------- alternatives (transparent, deterministic ranking) ----------
def search_alternatives(origin: str, destination: str, earliest_departure: str, original_arrival: str | None = None,
                        mode: str = "any", preference: str = "balanced", max_price_eur: float | None = None,
                        limit: int = 3) -> dict:
    earliest = datetime.fromisoformat(earliest_departure)
    orig_arr = datetime.fromisoformat(original_arrival) if original_arrival else None
    rows = []
    for t in _json("timetable.json"):
        if t["origin"] != origin.upper() or t["destination"] != destination.upper():
            continue
        if mode != "any" and t["mode"] != mode:
            continue
        dep, arr = datetime.fromisoformat(t["departs"]), datetime.fromisoformat(t["arrives"])
        if dep < earliest or (max_price_eur is not None and t["price_eur"] > max_price_eur):
            continue
        delay = int((arr - orig_arr).total_seconds() // 60) if orig_arr else None
        rows.append({**t, "delay_vs_original_min": delay, "_arr": arr})
    key = {"fastest": lambda r: r["_arr"],
           "cheapest": lambda r: (r["price_eur"], r["_arr"]),
           "balanced": lambda r: r["_arr"].timestamp() / 60 + r["price_eur"] * 2}[preference]
    rows.sort(key=key)
    for r in rows:
        r.pop("_arr")
    return {"preference": preference, "count": len(rows), "options": rows[:max(1, min(limit, 5))],
            "source": "sample timetable (demo data)"}


# ---------- weather (Open-Meteo, no API key) ----------
WMO = {0: "clear", 1: "mostly clear", 2: "partly cloudy", 3: "overcast", 45: "fog", 48: "fog", 51: "light drizzle",
       53: "drizzle", 55: "heavy drizzle", 61: "light rain", 63: "rain", 65: "heavy rain", 71: "light snow",
       73: "snow", 75: "heavy snow", 80: "rain showers", 81: "rain showers", 82: "violent showers", 95: "thunderstorm",
       96: "thunderstorm with hail", 99: "thunderstorm with hail"}


@lru_cache(maxsize=64)
def get_weather(city: str, days: int = 3) -> dict:
    days = max(1, min(int(days), 7))
    try:
        g = httpx.get("https://geocoding-api.open-meteo.com/v1/search", params={"name": city, "count": 1}, timeout=8).json()
        loc = g["results"][0]
        f = httpx.get("https://api.open-meteo.com/v1/forecast", timeout=8, params={
            "latitude": loc["latitude"], "longitude": loc["longitude"], "forecast_days": days, "timezone": "auto",
            "daily": "weathercode,temperature_2m_max,temperature_2m_min,precipitation_probability_max"}).json()["daily"]
        return {"available": True, "city": loc["name"], "country": loc.get("country"), "days": [
            {"date": f["time"][i], "summary": WMO.get(f["weathercode"][i], "n/a"), "t_min": f["temperature_2m_min"][i],
             "t_max": f["temperature_2m_max"][i], "rain_probability_pct": f["precipitation_probability_max"][i]}
            for i in range(len(f["time"]))], "source": "open-meteo.com"}
    except Exception:  # noqa: BLE001 — network down / unknown city: degrade gracefully
        return {"available": False, "city": city, "days": [], "source": "unavailable"}
