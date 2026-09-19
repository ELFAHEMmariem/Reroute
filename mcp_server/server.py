"""Reroute MCP server — travel-disruption tools for any MCP client (n8n, Claude Desktop, LangGraph...)."""
from __future__ import annotations

import hmac
import os
from typing import Literal

from mcp.server.fastmcp import FastMCP
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

import audit
import kb
import travel

mcp = FastMCP("reroute-travel", host="0.0.0.0", port=int(os.getenv("PORT", "8000")),
              stateless_http=True, json_response=True)


@mcp.tool()
@audit.audited
def get_trip(trip_id: str) -> dict:
    """Get a trip: legs (flights/trains), hotel, traveler language, preference and remaining budget."""
    return travel.get_trip(trip_id)


@mcp.tool()
@audit.audited
def assess_disruption(trip_id: str, leg_id: str, delay_minutes: int = 0, cancelled: bool = False,
                      cause: str = "unknown", notice_days: int = 0) -> dict:
    """Deterministic impact analysis: new arrival, connection buffer, missed connection, severity, passenger-rights estimate.
    ALWAYS use this instead of computing times or compensation yourself."""
    return travel.assess(trip_id, leg_id, delay_minutes, cancelled, cause, notice_days)


@mcp.tool()
@audit.audited
def search_alternatives(origin: str, destination: str, earliest_departure: str, original_arrival: str | None = None,
                        mode: Literal["any", "flight", "train"] = "any",
                        preference: Literal["balanced", "fastest", "cheapest"] = "balanced",
                        max_price_eur: float | None = None) -> dict:
    """Find ranked alternative connections (IATA/station codes, ISO datetimes with offset)."""
    return travel.search_alternatives(origin, destination, earliest_departure, original_arrival, mode, preference, max_price_eur)


@mcp.tool()
@audit.audited
def get_weather(city: str, days: int = 3) -> dict:
    """Short weather forecast for a city (next 1-7 days)."""
    return travel.get_weather(city, days)


@mcp.tool()
@audit.audited
def search_travel_rules(query: str, top_k: int = 3) -> dict:
    """Semantic search in the travel knowledge base (passenger rights, disruption playbooks, hotel etiquette)."""
    return {"results": kb.search(query, top_k)}


@mcp.custom_route("/health", methods=["GET"])
async def health(_: Request) -> JSONResponse:
    return JSONResponse({"status": "ok"})


class BearerAuth(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        token = os.getenv("MCP_TOKEN", "")
        if token and request.url.path != "/health":
            if not hmac.compare_digest(request.headers.get("authorization", ""), f"Bearer {token}"):
                return JSONResponse({"error": "unauthorized"}, status_code=401)
        return await call_next(request)


app = mcp.streamable_http_app()   # endpoint: /mcp
#app.add_middleware(BearerAuth)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", "8000")))
