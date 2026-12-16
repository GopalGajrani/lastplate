"""The live map.  python server.py  ->  http://localhost:8000"""
import json
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from core.dispatcher import Dispatcher
from core.graph import RoadGraph
from core.simulator import DATA, EVENING_END, City, load_into, make_evening

PORT = 8000
CITY, ROADS = City(), RoadGraph.load(DATA / "roads.json")
PAGE = Path(__file__).parent / "web" / "index.html"


@lru_cache(maxsize=5000)
def road_path(a, b):
    nodes = ROADS.path(CITY.sites[a]["node"], CITY.sites[b]["node"])
    return [ROADS.coords[n] for n in nodes]


def evening(query):
    """Replay the whole evening. Everything before a cancellation stays the same, so
    the page can simply ask again with one more cancellation and keep its clock."""
    seed = int(query.get("seed", ["1"])[0])
    volunteers = max(2, min(16, int(query.get("volunteers", ["8"])[0])))
    e = make_evening(CITY, seed, volunteers=volunteers, cancel_rate=0)
    for item in filter(None, query.get("cancel", [""])[0].split(",")):
        volunteer, time = item.split("@")
        e.cancellations.append((float(time), volunteer))
    where = lambda site: ROADS.coords[CITY.sites[site]["node"]]
    methods = {}
    for method in ("nearest", "lastplate"):
        live = load_into(Dispatcher(e.ngos, e.volunteers, CITY.travel, method), e)
        live.run_until(EVENING_END + 400)
        methods[method] = {"trips": live.trips, "log": sorted(live.log), "driving": live.driving}
    return {"offered": sum(d.meals for d in e.donations), "methods": methods,
            "donations": [dict(vars(d), at=where(d.site)) for d in e.donations],
            "ngos": [dict(vars(n), at=where(n.site)) for n in e.ngos],
            "volunteers": [dict(vars(v), at=where(v.site)) for v in e.volunteers]}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlparse(self.path)
        query = parse_qs(url.query)
        try:
            if url.path == "/":
                return self.reply(PAGE.read_bytes(), "text/html; charset=utf-8")
            if url.path == "/api/roads":
                return self.reply((DATA / "roads.json").read_bytes())
            if url.path == "/api/evening":
                return self.reply(json.dumps(evening(query)).encode())
            if url.path == "/api/path":
                a, b = int(query["a"][0]), int(query["b"][0])
                return self.reply(json.dumps(road_path(a, b)).encode())
        except (KeyError, ValueError, IndexError):
            return self.send_error(400, "Bad request")
        self.send_error(404)

    def reply(self, body, kind="application/json"):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    print(f"LastPlate is running at http://localhost:{PORT}  (Ctrl+C to stop)")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
