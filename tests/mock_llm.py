"""Mock OpenAI-compatible /v1/chat/completions server for WIRING tests only.

It does not classify anything intelligently: a few keyword rules produce
schema-valid JSON so every n8n branch (route, escalate, noise, retry, failure)
can be exercised without an API key. Accuracy numbers must come from a real model.

Run:  python3 tests/mock_llm.py   (listens on :8787)
Magic words in a message:  MOCK_GARBAGE -> invalid JSON on every call
"""

import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

EMPTY_IDS = {"account_ids": [], "invoice_numbers": [], "error_codes": [], "other": []}


def classify(text: str) -> dict:
    t = text.lower()
    c = {
        "category": "Technical Question",
        "priority": "Low", "reported_scope": "unknown",
        "security_concern": False, "needs_info": False, "multiple_issues": False, "confidence": 0.9,
        "core_issue": "Mock core issue.", "identifiers": dict(EMPTY_IDS), "disputed_amount": None, "currency": None,
        "urgency_signals": [], "summary": "Mock summary for wiring tests. Next step: review the ticket.",
    }
    if "out of the office" in t:
        return {**c, "category": "Not a request", "priority": None, "reported_scope": None,
                "core_issue": None, "summary": None, "confidence": 0.97}
    if "multiple users" in t or "all customers" in t:
        c.update(category="Incident/Outage", priority="High", reported_scope="multiple_users")
    elif "invoice" in t:
        nums = [float(x.replace(",", "")) for x in re.findall(r"\$([\d,]+)", text)]
        c.update(category="Billing Issue", priority="Medium",
                 disputed_amount=abs(nums[0] - nums[1]) if len(nums) > 1 else None, currency="USD" if len(nums) > 1 else None)
    elif "error" in t or "not working" in t:
        c.update(category="Bug Report", priority="High")
    if "not working" in t and len(t) < 300:
        c.update(needs_info=True, confidence=0.5)
    if "another company" in t:
        c.update(security_concern=True)
    return c


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        user = body["messages"][-1]["content"]
        schema = body.get("response_format", {}).get("json_schema", {}).get("name")
        if "MOCK_GARBAGE" in user:
            content = "sorry, I cannot produce JSON"
        else:
            msg = user.split("<customer_message>")[-1].split("</customer_message>")[0]
            content = json.dumps(classify(msg))
        out = {
            "id": "mock", "object": "chat.completion", "model": body.get("model"),
            "choices": [{"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
        }
        data = json.dumps(out).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    print("mock LLM on http://0.0.0.0:8787/v1")
    ThreadingHTTPServer(("0.0.0.0", 8787), Handler).serve_forever()
