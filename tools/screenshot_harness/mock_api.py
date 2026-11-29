"""Local screenshot harness: serves the REAL backend service functions over plain HTTP
(no auth, no DB). Used only to render the UI with real computed output."""
import json, sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
sys.path.insert(0, "/tmp/sl/src")
from suspensionlab.backend.services.stint_plan import StintRequest, build_stint_plan

ROUTES = {
    "/api/v1/apexsim/stint-plan": lambda b: build_stint_plan(StintRequest(**b)),
}
from suspensionlab.backend.services.prerace_brief import WeekendPlanRequest, build_weekend_plan, PreRaceBriefRequest, build_brief
ROUTES_BRIEF = True
ROUTES["/api/v1/prerace/brief"] = lambda b: build_brief(PreRaceBriefRequest(**b))
ROUTES["/api/v1/prerace/weekend-plan"] = lambda b: build_weekend_plan(WeekendPlanRequest(**b))
from suspensionlab.backend.services import run_registry as _rr
def _http(fn):
    def w(b):
        out = fn(b)
        if isinstance(out, dict) and out.get("ok") is False:
            raise _Refuse(out)
        return out
    return w
class _Refuse(Exception):
    def __init__(self, d): self.d = d
ROUTES["/api/v1/runs/budget"] = _http(lambda b: _rr.build_budget(_rr.BudgetRequest(**b)))
ROUTES["/api/v1/runs/seal"] = _http(lambda b: _rr.seal_run(_rr.RunRecordRequest(**b)))
ROUTES["/api/v1/runs/verify"] = lambda b: {"intact": _rr.verify_sealed(b["record"], b["sha256"])}
try:
    from suspensionlab.backend.services.apexsim_maps import AeroMapRequest, evaluate_aero_map, TireLoadRequest, evaluate_tire_load_sensitivity
    ROUTES["/api/v1/apexsim/aero-map/evaluate"] = lambda b: evaluate_aero_map(AeroMapRequest(**b))
    ROUTES["/api/v1/apexsim/tire-load-sensitivity"] = lambda b: evaluate_tire_load_sensitivity(TireLoadRequest(**b))
except Exception as e:
    print("maps not loaded", e)

class H(BaseHTTPRequestHandler):
    def do_POST(self):
        n = int(self.headers.get("content-length", 0)); body = json.loads(self.rfile.read(n) or b"{}")
        path = self.path.split("?")[0]
        fn = ROUTES.get(path)
        if not fn:
            self.send_response(404); self.end_headers(); self.wfile.write(b'{"detail":"no mock"}'); return
        try:
            out = json.dumps(fn(body)).encode(); code = 200
        except _Refuse as e:
            out = json.dumps({"detail": e.d}).encode(); code = 422
        except Exception as e:
            out = json.dumps({"detail": str(e)}).encode(); code = 422
        self.send_response(code); self.send_header("content-type", "application/json"); self.end_headers(); self.wfile.write(out)
    def do_GET(self):
        self.send_response(200); self.send_header("content-type", "application/json"); self.end_headers(); self.wfile.write(b"{}")
    def log_message(self, *a): pass
ThreadingHTTPServer(("127.0.0.1", 8000), H).serve_forever()
