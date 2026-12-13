# The supplier service from Chapter 4, with a switch that makes it misbehave
# (companion repo: ch05/flaky_api.py)
import json, threading, time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs
import fake_catalogue_api as base

MODE = {"fail_next": 0, "delay_next": 0.0, "down": False, "calls": 0}   # the switches

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        MODE["calls"] += 1                                   # count every request
        url = urlparse(self.path)
        if MODE["down"] or MODE["fail_next"] > 0:            # pretend to be overloaded
            if MODE["fail_next"] > 0:
                MODE["fail_next"] -= 1
            self.send_response(503); self.end_headers(); return
        if MODE["delay_next"] > 0:                           # pretend to be slow
            wait, MODE["delay_next"] = MODE["delay_next"], 0.0
            time.sleep(wait)
        if url.path != "/products":
            self.send_response(404); self.end_headers(); return
        q = parse_qs(url.query)
        page = int(q.get("page", ["1"])[0]); per = int(q.get("per_page", ["10"])[0])
        items = base.PRODUCTS[(page - 1) * per: page * per]
        body = {"items": items, "next_page": page + 1 if page * per < len(base.PRODUCTS) else None}
        data = json.dumps(body).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
    def log_message(self, *args):
        pass

def start(port=8766):
    server = HTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
