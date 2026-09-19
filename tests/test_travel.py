import pytest
import travel
from pathlib import Path


@pytest.fixture(autouse=True)
def data_dir(monkeypatch):
    monkeypatch.setattr(travel, "DATA_DIR", Path("data"))


def test_haversine_tunis_paris():
    assert 1300 < travel.haversine_km(36.851, 10.227, 49.0097, 2.5479) < 1600


def test_delay_causes_missed_connection():
    r = travel.assess("TRIP-001", "L1", delay_minutes=95, cause="technical")
    assert r["missed_connection"] and r["severity"] == "critical"
    assert r["next_leg"]["buffer_minutes"] == 15
    assert r["rights"]["eligible"] == "no"          # < 3h delay


def test_minor_weather_delay_is_info():
    r = travel.assess("TRIP-001", "L1", delay_minutes=25, cause="weather")
    assert r["severity"] == "info" and not r["missed_connection"] and r["next_leg"]["buffer_minutes"] == 85


def test_cancellation_eu261_eligible():
    r = travel.assess("TRIP-001", "L1", cancelled=True, cause="technical")
    assert r["rights"]["applicable"] and r["rights"]["eligible"] == "yes" and r["rights"]["amount_eur"] == 250


def test_weather_cancellation_unlikely():
    r = travel.assess("TRIP-001", "L1", cancelled=True, cause="weather")
    assert r["rights"]["eligible"] == "unlikely" and r["rights"]["amount_eur"] == 0


def test_rail_refund_tiers():
    assert travel.rail_rights({"origin": {"country": "FR"}, "price_eur": 100}, 130, False)["amount_eur"] == 50
    assert travel.rail_rights({"origin": {"country": "FR"}, "price_eur": 100}, 70, False)["amount_eur"] == 25
    assert travel.rail_rights({"origin": {"country": "FR"}, "price_eur": 100}, 10, False)["amount_eur"] == 0


def test_alternatives_ranking_and_budget():
    r = travel.search_alternatives("CDG", "LYP", "2026-10-12T14:00:00+02:00", "2026-10-12T15:05:00+02:00", preference="cheapest")
    assert r["options"][0]["id"] == "TGV-6617"
    r = travel.search_alternatives("CDG", "LYP", "2026-10-12T14:00:00+02:00", max_price_eur=45)
    assert all(o["price_eur"] <= 45 for o in r["options"])


def test_unknown_trip():
    with pytest.raises(ValueError):
        travel.get_trip("NOPE")
