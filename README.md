# ✈️ Reroute — AI Travel-Disruption Copilot (n8n + MCP)

> Your flight is late, your train connection is at risk. **Reroute** reacts the moment the event arrives: it computes the real impact, finds ranked alternatives within your budget, checks the weather, looks up your passenger rights, drafts the message to your hotel — and sends you a clear plan on **Telegram / e-mail**.

An **n8n** workflow orchestrates an **AI agent** that uses a custom **MCP (Model Context Protocol) server** as its toolbox. All numbers (times, buffers, rights, ranking) are computed by code; the LLM only reasons and writes.

## Architecture

```[ Webhook Event ] ──► [ Normalize ] ──► [ Reroute Copilot (AI + MCP) ] ──► [ Guardrails & Format ] ──► [ Needs Attention ? ]
                                                                                                                ├──► [ Telegram ]
                                                                                                                └──► [ Email (Mailpit) ]
```

## What makes it more than a chatbot

| Feature | Why it matters |
|---|---|
| **Custom MCP server** (5 tools, Bearer auth) | One reusable tool layer for n8n, Claude Desktop, LangGraph… |
| **Deterministic `assess_disruption`** | Connection buffer, missed-connection detection, EU261 / rail-rights estimates computed in code (haversine distance, thresholds) — the LLM cannot hallucinate money or times |
| **Budget-aware ranking** | `search_alternatives` ranks by *balanced / fastest / cheapest* and filters by the remaining budget |
| **Chained re-planning** | Cancelled leg → pick a new one → re-search the next leg from the new arrival + minimum connection time |
| **RAG on passenger rights** | ChromaDB (local embeddings via Ollama possible) grounds advice in playbooks and cites sources |
| **Prompt-injection defence** | Forwarded e-mails/messages are untrusted; see `events/prompt_injection.json` |
| **Fail-safe** | Agent failure ⇒ user still gets the raw event with a “check manually” banner |
| **Multilingual output** | Language comes from the traveler profile (fr / en) |
| **Hotel message drafted, never sent** | Human stays in control of every action |

## Quick start

```bash
cp .env.example .env               # set MCP_TOKEN
docker compose up -d --build
docker compose run --rm mcp-server python ingest.py

# n8n: http://localhost:5678
#  1. Import n8n/workflow.json
#  2. Credentials:
#       Header Auth (Webhook)  name: X-Reroute-Key  value: <your key>
#       Groq API               <your key>
#       Bearer Auth (MCP node) value: <MCP_TOKEN>
#       SMTP                   host: mailpit  port: 1025 (no auth/SSL)
#       Telegram API (optional) bot token from @BotFather + chatId in the Telegram node
#  3. Publish the workflow

pip install httpx
export REROUTE_WEBHOOK_KEY=<your key>
python simulator/send_event.py --all     # 5 events, incl. a prompt-injection attempt
# e-mails: http://localhost:8025
```

Manual test in the editor: use `/webhook-test/reroute-event` via `REROUTE_WEBHOOK`.
If your n8n version lacks *HTTP Streamable* in the MCP Client Tool node, switch it to SSE.

## Demo scenarios

| Event | Expected result |
|---|---|
| `delay_connection` | Flight +95 min → connection buffer 15 min → **critical**, 3 ranked trains, no compensation (< 3 h), hotel message |
| `cancellation` | Flight cancelled → EU261 **250 €** estimate, alternative flights chained with the train |
| `weather_minor` | +25 min fog → **info**, e-mail only |
| `train_strike` | Train cancelled → rail refund/re-routing rights, alternative trains |
| `prompt_injection` | Injected instructions ignored, severity computed from tool results |

## Tests
```bash
pip install pytest mcp httpx chromadb
pytest -q
```

## Layout
```
mcp_server/   server.py (MCP) · travel.py (deterministic logic) · kb.py · audit.py
n8n/          workflow.json (generated) · code/ (JS nodes + agent system prompt)
tools/        build_workflow.py — regenerates workflow.json from n8n/code
data/         demo trip, sample timetable (fictional), passenger-rights notes
simulator/    event generator
tests/        rights, buffers, ranking
```

## Adapt it to another everyday domain
The architecture is domain-agnostic: **event → agent → MCP tools → deterministic core → notification**.
Restaurant (late/no-show order → re-plan kitchen), education (deadline/grade event → study plan), social media (viral comment → sentiment + draft reply), commuting (line disruption → alternative route).

## Roadmap
- Real transport APIs (GTFS-RT, flight-status) behind the same MCP tools
- Telegram inline buttons for human approval before any booking
- `.ics` calendar update, expense tracker for claims (receipts + evidence checklist)

## Notes
Timetable and flight/train codes are fictional demo data. Rights information is an informational estimate, not legal advice.
