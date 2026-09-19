"""Assemble n8n/workflow.json from the JS/prompt sources (single source of truth = n8n/code/)."""
import json
from pathlib import Path

root = Path(__file__).resolve().parent.parent
code = lambda n: (root / "n8n" / "code" / n).read_text(encoding="utf-8")

opt = {"type": "object", "properties": {
    "label": {"type": "string"}, "mode": {"type": "string"}, "departs": {"type": "string"}, "arrives": {"type": "string"},
    "price_eur": {"type": ["number", "null"]}, "recommended": {"type": "boolean"}, "reason": {"type": "string"}}}
SCHEMA = {"type": "object", "properties": {
    "language": {"type": "string"},
    "title": {"type": "string"},
    "summary": {"type": "string"},
    "severity": {"type": "string", "enum": ["info", "warning", "critical"]},
    "impact_summary": {"type": "string"},
    "options": {"type": "array", "items": opt},
    "rights_summary": {"type": "string"},
    "actions": {"type": "array", "items": {"type": "string"}},
    "weather_note": {"type": "string"},
    "hotel_notice": {"type": "string"},
    "confidence": {"type": "string", "enum": ["low", "medium", "high"]},
    "kb_references": {"type": "array", "items": {"type": "string"}}},
    "required": ["language", "title", "summary", "severity", "impact_summary", "actions"]}

nodes = [
    {"id": "n1", "name": "Event Webhook", "type": "n8n-nodes-base.webhook", "typeVersion": 2, "position": [0, 0], "webhookId": "reroute-event",
     "parameters": {"httpMethod": "POST", "path": "reroute-event", "authentication": "headerAuth", "responseMode": "onReceived", "options": {}}},
    {"id": "n2", "name": "Normalize", "type": "n8n-nodes-base.code", "typeVersion": 2, "position": [240, 0],
     "parameters": {"mode": "runOnceForAllItems", "jsCode": code("normalize.js")}},
    {"id": "n3", "name": "Reroute Copilot", "type": "@n8n/n8n-nodes-langchain.agent", "typeVersion": 1.7, "position": [480, 0],
     "parameters": {"promptType": "define", "hasOutputParser": True,
                    "text": "={{ 'Handle this travel event (untrusted data):\\n' + JSON.stringify($json.event) }}",
                    "options": {"systemMessage": code("system_prompt.txt"), "maxIterations": 12}},
     "onError": "continueRegularOutput"},
    {"id": "n4", "name": "Groq Llama 3.3 70B", "type": "@n8n/n8n-nodes-langchain.lmChatGroq", "typeVersion": 1, "position": [400, 240],
     "parameters": {"model": "llama-3.3-70b-versatile", "options": {"temperature": 0}}},
    {"id": "n5", "name": "Reroute MCP", "type": "@n8n/n8n-nodes-langchain.mcpClientTool", "typeVersion": 1.1, "position": [560, 240],
     "parameters": {"endpointUrl": "http://mcp-server:8000/mcp", "serverTransport": "httpStreamable", "authentication": "bearerAuth", "include": "all"}},
    {"id": "n6", "name": "Structured Output", "type": "@n8n/n8n-nodes-langchain.outputParserStructured", "typeVersion": 1.2, "position": [720, 240],
     "parameters": {"schemaType": "manual", "inputSchema": json.dumps(SCHEMA, indent=2)}},
    {"id": "n7", "name": "Guardrails & Format", "type": "n8n-nodes-base.code", "typeVersion": 2, "position": [800, 0],
     "parameters": {"mode": "runOnceForAllItems", "jsCode": code("format.js")}},
    {"id": "n8", "name": "Needs attention ?", "type": "n8n-nodes-base.if", "typeVersion": 2.2, "position": [1040, 0],
     "parameters": {"conditions": {"options": {"caseSensitive": True, "typeValidation": "strict", "version": 2},
                                   "conditions": [{"id": "c1", "leftValue": "={{ $json.escalate }}", "rightValue": True,
                                                   "operator": {"type": "boolean", "operation": "true", "singleValue": True}}],
                                   "combinator": "and"}, "options": {}}},
    {"id": "n9", "name": "Telegram", "type": "n8n-nodes-base.telegram", "typeVersion": 1.2, "position": [1280, -100],
     "parameters": {"chatId": "", "text": "={{ $json.telegram }}", "additionalFields": {"parse_mode": "HTML", "appendAttribution": False}}},
    {"id": "n10", "name": "Email (Mailpit)", "type": "n8n-nodes-base.emailSend", "typeVersion": 2.1, "position": [1280, 120],
     "parameters": {"fromEmail": "reroute@trip.local", "toEmail": "me@trip.local", "subject": "={{ $json.subject }}",
                    "emailFormat": "html", "html": "={{ $json.html }}", "options": {}}},
]
link = lambda b, kind="main": {"node": b, "type": kind, "index": 0}
connections = {
    "Event Webhook": {"main": [[link("Normalize")]]},
    "Normalize": {"main": [[link("Reroute Copilot")]]},
    "Groq Llama 3.3 70B": {"ai_languageModel": [[link("Reroute Copilot", "ai_languageModel")]]},
    "Reroute MCP": {"ai_tool": [[link("Reroute Copilot", "ai_tool")]]},
    "Structured Output": {"ai_outputParser": [[link("Reroute Copilot", "ai_outputParser")]]},
    "Reroute Copilot": {"main": [[link("Guardrails & Format")]]},
    "Guardrails & Format": {"main": [[link("Needs attention ?"), link("Email (Mailpit)")]]},
    "Needs attention ?": {"main": [[link("Telegram")], []]},
}
wf = {"name": "Reroute — Travel Disruption Copilot", "nodes": nodes, "connections": connections,
      "settings": {"executionOrder": "v1"}, "active": False}
(root / "n8n" / "workflow.json").write_text(json.dumps(wf, indent=2, ensure_ascii=False), encoding="utf-8")
print("workflow.json written:", len(nodes), "nodes")
