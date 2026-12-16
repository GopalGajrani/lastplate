"""The road network and Dijkstra's algorithm."""
import json

from .heap import IndexedMinHeap


class RoadGraph:
    """Directed graph. Edge weights are driving minutes."""

    def __init__(self):
        self.coords = []     # node -> (lat, lon)
        self.adj = []        # node -> list of (neighbour, minutes)

    def add_node(self, lat, lon):
        self.coords.append((lat, lon))
        self.adj.append([])
        return len(self.coords) - 1

    def add_edge(self, u, v, minutes):
        if minutes < 0:
            raise ValueError("Dijkstra needs non-negative weights")
        self.adj[u].append((v, minutes))

    @classmethod
    def load(cls, path):
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
        g = cls()
        for lat, lon in raw["nodes"]:
            g.add_node(lat, lon)
        for u, v, minutes in raw["edges"]:
            g.add_edge(u, v, minutes)
        return g

    def dijkstra(self, source, targets=None):
        """Shortest time from source. Stops early once all targets are settled.

        Returns (dist, parent) dictionaries. O((V + E) log V).
        """
        waiting = set(targets) if targets is not None else None
        dist, parent = {source: 0.0}, {source: None}
        settled = set()
        heap = IndexedMinHeap()
        heap.push(source, 0.0)
        while heap:
            u, d = heap.pop()
            settled.add(u)              # d is final: no cheaper way can appear later
            if waiting is not None:
                waiting.discard(u)
                if not waiting:
                    break
            for v, w in self.adj[u]:
                if v not in settled and d + w < dist.get(v, float("inf")):
                    dist[v] = d + w
                    parent[v] = u
                    heap.push(v, d + w)
        return {n: dist[n] for n in settled}, parent

    def path(self, source, target):
        dist, parent = self.dijkstra(source, [target])
        if target not in dist:
            return []
        out = [target]
        while parent[out[-1]] is not None:
            out.append(parent[out[-1]])
        return out[::-1]
