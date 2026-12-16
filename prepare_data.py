"""Turn raw OpenStreetMap exports into the small files LastPlate uses.

    python prepare_data.py roads.json places.json

Keeps the largest set of junctions that can all reach each other, and merges
points that only bend a road, so Dijkstra has far fewer nodes to visit.
"""
import json
import math
import random
import sys
from pathlib import Path

DATA = Path(__file__).parent / "data"
# Assumed average evening speeds in km/h. These are our guesses, not measured traffic.
SPEED = {"motorway": 45, "trunk": 35, "primary": 28, "secondary": 25, "tertiary": 22,
         "unclassified": 18, "residential": 15, "living_street": 10}


def metres(a, b):
    k = math.cos(math.radians((a[0] + b[0]) / 2))
    return 111_200 * math.hypot(a[0] - b[0], (a[1] - b[1]) * k)


def reachable(adj, start):
    seen, stack = {start}, [start]
    while stack:
        for v in adj.get(stack.pop(), ()):
            if v not in seen:
                seen.add(v)
                stack.append(v)
    return seen


def build_roads(raw):
    pos = {e["id"]: (e["lat"], e["lon"]) for e in raw if e["type"] == "node"}
    out, into = {}, {}

    def link(u, v, minutes):
        if minutes < out.setdefault(u, {}).get(v, float("inf")):
            out[u][v] = minutes
            into.setdefault(v, {})[u] = minutes

    for way in (e for e in raw if e["type"] == "way"):
        tags = way["tags"]
        if tags.get("access") in ("private", "no"):
            continue
        kmh = SPEED[tags["highway"].replace("_link", "")]
        oneway = tags.get("oneway")
        both = oneway not in ("yes", "1", "true", "-1") and not (
            tags["highway"].startswith("motorway") or tags.get("junction") == "roundabout")
        nodes = [n for n in way["nodes"] if n in pos]
        if oneway == "-1":
            nodes.reverse()
        for u, v in zip(nodes, nodes[1:]):
            minutes = metres(pos[u], pos[v]) / 1000 / kmh * 60
            link(u, v, minutes)
            if both:
                link(v, u, minutes)

    # Largest strongly connected part: what a busy junction can reach and be reached from.
    best = set()
    for start in sorted(out, key=lambda n: -len(out[n]))[:5]:
        part = reachable(out, start) & reachable(into, start)
        best = max(best, part, key=len)
    for table in (out, into):
        for n in list(table):
            if n not in best:
                del table[n]
            else:
                table[n] = {m: w for m, w in table[n].items() if m in best}
    before = len(best)

    # Merge points that have exactly two neighbours and only pass traffic through.
    for n in list(best):
        a, b = set(into[n]), set(out[n])
        around = a | b
        if len(around) != 2 or not (a == b or (len(a) == len(b) == 1)):
            continue
        for p in a:
            for q in b:
                if p != q:
                    link(p, q, into[n][p] + out[n][q])
        for p in a:
            del out[p][n]
        for q in b:
            del into[q][n]
        del out[n], into[n]
        best.discard(n)
    ids = {n: i for i, n in enumerate(sorted(best))}
    print(f"{before} road points, {len(ids)} after merging")
    return ([[round(c, 6) for c in pos[n]] for n in ids],
            [[ids[u], ids[v], round(w, 4)] for u in ids for v, w in out[u].items()])


def build_sites(raw, nodes):
    def kind(t):
        if t.get("amenity") == "social_facility" or t.get("office") in ("ngo", "charity"):
            return "ngo"
        if t.get("amenity") in ("restaurant", "events_venue") or t.get("tourism") == "hotel":
            return "donor"

    groups, seen = {"ngo": [], "donor": []}, set()
    for e in raw:
        t = e.get("tags", {})
        name, k = t.get("name:en") or t.get("name"), kind(t)
        point = e.get("center", e)
        if not (name and k and "lat" in point) or name in seen:
            continue
        seen.add(name)
        here = (point["lat"], point["lon"])
        node = min(range(len(nodes)), key=lambda i: (nodes[i][0] - here[0]) ** 2
                   + (nodes[i][1] - here[1]) ** 2)
        if metres(here, nodes[node]) < 300:
            groups[k].append({"name": name, "node": node})
    rng = random.Random(7)
    print({k: len(v) for k, v in groups.items()}, "named places near a road")
    donors = rng.sample(groups["donor"], min(90, len(groups["donor"])))
    ngos = rng.sample(groups["ngo"], min(40, len(groups["ngo"])))
    # The locations are real but every donation and need is simulated, so real
    # organisations are not named.
    donors = [{"name": f"Kitchen {i + 1}", "node": s["node"]} for i, s in enumerate(donors)]
    ngos = [{"name": f"NGO {i + 1}", "node": s["node"]} for i, s in enumerate(ngos)]
    homes = [{"name": f"Volunteer start {i + 1}", "node": rng.randrange(len(nodes))}
             for i in range(40)]
    return ([dict(s, kind="donor") for s in donors] + [dict(s, kind="ngo") for s in ngos]
            + [dict(s, kind="volunteer") for s in homes])


def main(roads, places):
    read = lambda p: json.loads(Path(p).read_text(encoding="utf-8"))["elements"]
    nodes, edges = build_roads(read(roads))
    sites = build_sites(read(places), nodes)
    (DATA / "roads.json").write_text(json.dumps({"nodes": nodes, "edges": edges}))
    from core.graph import RoadGraph
    graph = RoadGraph.load(DATA / "roads.json")
    where = [s["node"] for s in sites]
    table = []
    for n in where:
        dist, _ = graph.dijkstra(n, where)
        table.append([round(dist[m], 3) for m in where])
    (DATA / "sites.json").write_text(
        json.dumps({"sites": sites, "travel": table}, ensure_ascii=False), encoding="utf-8")
    flat = sorted(x for row in table for x in row if x)
    print(f"{len(edges)} roads, {len(sites)} sites, median trip {flat[len(flat) // 2]:.0f} min, "
          f"longest {flat[-1]:.0f} min")


if __name__ == "__main__":
    main(*sys.argv[1:3])
