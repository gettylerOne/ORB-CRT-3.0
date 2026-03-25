from __future__ import annotations

import json
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from audit_logger import AuditLogger
from crt_live_detector import CRTLiveDetector
from live_config import LiveConfig
from live_data_feed import normalize_bar_payload
from orb_live_detector import OrbLiveDetector
from orb_bot import load_dotenv
from session_clock import SessionClock
from strategy_router import StrategyRouter


class LiveRuntime:
    def __init__(self, cfg: LiveConfig):
        self.cfg = cfg
        self.clock = SessionClock(cfg)
        self.orb_detector = OrbLiveDetector(cfg)
        self.crt_detector = CRTLiveDetector(symbol=cfg.symbol)
        self.router = StrategyRouter()
        self.logger = AuditLogger(cfg)

    def process_bar(self, payload: dict) -> dict:
        bar = normalize_bar_payload(payload)
        session = self.clock.evaluate_bar(bar)
        session_payload = asdict(session)
        self.logger.log("bar_received", {"bar": bar, "session": session_payload})

        orb_event = self.orb_detector.on_bar(bar)
        self.logger.log(
            "orb_reviewed",
            {
                "strategy": orb_event.strategy,
                "phase": orb_event.phase,
                "fired": orb_event.fired,
                "decision": orb_event.decision,
                "session": session_payload,
            },
        )

        crt_event = self.crt_detector.on_bar(bar)
        router = self.router.route(session_payload, orb_event, crt_event)
        self.logger.log(
            "routing_outcome",
            {
                "orb_phase": orb_event.phase,
                "orb_eligible": router.orb_eligible,
                "crt_eligible": router.crt_eligible,
                "crt_phase": crt_event.phase,
                "route_phase": router.route_phase,
                "surfaced_count": len(router.surfaced_alerts),
                "surfaced_strategies": [alert["strategy"] for alert in router.surfaced_alerts],
                "session": session_payload,
            },
        )

        if router.crt_eligible:
            self.logger.log(
                "crt_reviewed",
                {
                    "strategy": crt_event.strategy,
                    "phase": crt_event.phase,
                    "fired": crt_event.fired,
                    "decision": crt_event.decision,
                    "session": session_payload,
                },
            )
        else:
            self.logger.log(
                "crt_not_eligible",
                {
                    "strategy": crt_event.strategy,
                    "phase": crt_event.phase,
                    "session": session_payload,
                },
            )

        response = {
            "ok": True,
            "dry_run": self.cfg.dry_run,
            "orb": {
                "strategy": orb_event.strategy,
                "phase": orb_event.phase,
                "fired": orb_event.fired,
                "alert_id": orb_event.alert_id,
                "alert_text": orb_event.alert_text,
                "decision": orb_event.decision,
            },
            "crt": {
                "strategy": crt_event.strategy,
                "phase": crt_event.phase,
                "fired": crt_event.fired,
                "alert_id": crt_event.alert_id,
                "alert_text": crt_event.alert_text,
                "decision": crt_event.decision,
                "eligible": router.crt_eligible,
                "provisional": True,
            },
            "router": {
                "orb_eligible": router.orb_eligible,
                "crt_eligible": router.crt_eligible,
                "route_phase": router.route_phase,
                "surfaced_count": len(router.surfaced_alerts),
                "surfaced_strategies": [alert["strategy"] for alert in router.surfaced_alerts],
            },
            "surfaced_alerts": router.surfaced_alerts,
            "session": session_payload,
        }
        for index, alert in enumerate(router.surfaced_alerts, start=1):
            self.logger.log(
                "dry_run_alert",
                {
                    "alert_index": index,
                    "alert": alert,
                    "route_phase": router.route_phase,
                    "session": session_payload,
                },
            )
        return response


load_dotenv(override=False)
CFG = LiveConfig()
RUNTIME = LiveRuntime(CFG)


class Handler(BaseHTTPRequestHandler):
    def _json_response(self, code: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path == "/health":
            self._json_response(200, {"ok": True, "service": "orb-crt-live-dry-run", "dry_run": CFG.dry_run, "symbol": CFG.symbol})
            return
        self._json_response(404, {"ok": False, "error": "Not found"})

    def do_POST(self) -> None:
        if self.path != "/bar":
            self._json_response(404, {"ok": False, "error": "Not found"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length).decode("utf-8")
            payload = json.loads(raw)
            result = RUNTIME.process_bar(payload)
            self._json_response(200, result)
        except Exception as exc:
            RUNTIME.logger.log("runtime_error", {"error": str(exc)})
            self._json_response(400, {"ok": False, "error": str(exc)})

    def log_message(self, fmt: str, *args) -> None:
        return


def main() -> None:
    server = ThreadingHTTPServer((CFG.bind_host, CFG.bind_port), Handler)
    print(f"ORB + CRT live dry-run listening on http://{CFG.bind_host}:{CFG.bind_port} for symbol={CFG.symbol}")
    print(f"Dry run mode: {CFG.dry_run}")
    print(f"Audit log: {CFG.audit_log_path}")
    server.serve_forever()


if __name__ == "__main__":
    main()
