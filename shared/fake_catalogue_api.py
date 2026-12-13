# A tiny stand in for a supplier's product web service (companion repo: ch04/fake_catalogue_api.py)
import json, threading
import numpy as np
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs

_rng = np.random.default_rng(8)
_categories = ["Kitchen", "Lighting", "Bedroom", "Garden", "Storage"]
_suppliers = [("Nordic Wares", "Sweden"), ("Casa Norte", "Brazil"), ("Kyoto Home", "Japan"), ("Lakeside Goods", "Canada")]
PRODUCTS = []
for i in range(1, 41):
    s = _suppliers[int(_rng.integers(0, 4))]
    PRODUCTS.append({"product_id": f"P{i:03d}", "name": f"Item {i}",
                     "category": _categories[int(_rng.integers(0, 5))],
                     "list_price": round(float(_rng.uniform(9, 90)), 2),
                     "supplier": {"name": s[0], "country": s[1]}})

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlparse(self.path)
        if url.path != "/products":
            self.send_response(404); self.end_headers(); return
        q = parse_qs(url.query)
        page = int(q.get("page", ["1"])[0]); per = int(q.get("per_page", ["10"])[0])
        items = PRODUCTS[(page - 1) * per: page * per]
        body = {"items": items, "next_page": page + 1 if page * per < len(PRODUCTS) else None}
        data = json.dumps(body).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
    def log_message(self, *args):     # keep the notebook quiet
        pass

def start(port=8765):
    server = HTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
