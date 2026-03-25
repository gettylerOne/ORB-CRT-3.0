#!/usr/bin/env python3
import json
import os
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib import request


def env_str(name: str, default: str) -> str:
    return os.getenv(name, default).strip()


def env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)).strip())
    except (TypeError, ValueError):
        return default


def parse_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    return str(value).strip().lower() in {"1", "true", "yes", "y", "on"}


def load_dotenv(path: str = ".env"):
    if not os.path.exists(path):
        return
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip("\"").strip("'")
            if key and key not in os.environ:
                os.environ[key] = value


load_dotenv()
BRIDGE_HOST = env_str("BRIDGE_HOST", "0.0.0.0")
BRIDGE_PORT = env_int("BRIDGE_PORT", 9000)
BOT_BAR_URL = env_str("BOT_BAR_URL", "http://127.0.0.1:8100/bar")
ALLOWED_SYMBOL = env_str("SYMBOL", "/MES")


def now_utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def forward_to_bot(payload: dict) -> dict:
    raw = json.dumps(payload).encode("utf-8")
    req = request.Request(BOT_BAR_URL, data=raw, method="POST", headers={"Content-Type": "application/json"})
    with request.urlopen(req, timeout=10) as resp:
        body = resp.read().decode("utf-8")
        return json.loads(body)


def normalize_tv_payload(src: dict) -> dict:
    symbol = str(src.get("symbol", ALLOWED_SYMBOL)).strip()
    if symbol and ALLOWED_SYMBOL and symbol != ALLOWED_SYMBOL:
        raise ValueError(f"Unexpected symbol '{symbol}' (expected '{ALLOWED_SYMBOL}')")

    ts = src.get("ts") or src.get("time") or now_utc_iso()
    return {
        "ts": ts,
        "open": float(src["open"]),
        "high": float(src["high"]),
        "low": float(src["low"]),
        "close": float(src["close"]),
        "vwap": float(src["vwap"]),
        "major_news": parse_bool(src.get("major_news", False)),
    }


class Handler(BaseHTTPRequestHandler):
    def _json_response(self, code: int, payload: dict):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            self._json_response(
                200,
                {
                    "ok": True,
                    "service": "tradingview-bridge",
                    "bot_bar_url": BOT_BAR_URL,
                    "allowed_symbol": ALLOWED_SYMBOL,
                },
            )
            return
        self._json_response(404, {"ok": False, "error": "Not found"})

    def do_POST(self):
        if self.path != "/tv":
            self._json_response(404, {"ok": False, "error": "Not found"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length).decode("utf-8")
            source = json.loads(raw)
            bar_payload = normalize_tv_payload(source)
            result = forward_to_bot(bar_payload)
            self._json_response(200, {"ok": True, "forwarded": bar_payload, "bot_result": result})
        except Exception as exc:
            self._json_response(400, {"ok": False, "error": str(exc)})

    def log_message(self, fmt: str, *args):
        return


def main():
    server = ThreadingHTTPServer((BRIDGE_HOST, BRIDGE_PORT), Handler)
    print(
        f"TradingView bridge listening on http://{BRIDGE_HOST}:{BRIDGE_PORT} "
        f"(POST /tv -> {BOT_BAR_URL})"
    )
    server.serve_forever()


if __name__ == "__main__":
    main()
