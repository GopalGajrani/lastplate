"""Min-cost max-flow by successive shortest paths.

Repeatedly find the cheapest path that can still carry flow and fill it. Each
edge gets a reverse edge, so a later path can undo an earlier choice. That undo
is what a greedy method lacks.

Reverse edges have negative cost, which would break Dijkstra. Node potentials
shift every cost so it is non-negative without changing which path is cheapest.
"""
from .heap import IndexedMinHeap

INF = float("inf")


class MinCostFlow:
    def __init__(self, n):
        self.n = n
        self.out = [[] for _ in range(n)]   # node -> edge ids
        self.to, self.cap, self.cost = [], [], []

    def add_edge(self, u, v, capacity, cost):
        """Costs must be non-negative integers. Returns an id for flow_on()."""
        if cost < 0 or cost != int(cost):
            raise ValueError("cost must be a non-negative integer")
        edge_id = len(self.to)
        self.out[u].append(edge_id)
        self.to.append(v); self.cap.append(capacity); self.cost.append(cost)
        self.out[v].append(edge_id + 1)     # the reverse edge is always id ^ 1
        self.to.append(u); self.cap.append(0); self.cost.append(-cost)
        return edge_id

    def flow_on(self, edge_id):
        return self.cap[edge_id ^ 1]

    def solve(self, s, t):
        potential = [0] * self.n
        total_flow = total_cost = 0
        while True:
            dist, via = self._cheapest_path(s, potential)
            if dist[t] == INF:
                return total_flow, total_cost
            for v in range(self.n):
                if dist[v] < INF:
                    potential[v] += dist[v]
            # How much fits through the narrowest edge of this path?
            push, v = INF, t
            while v != s:
                e = via[v]
                push = min(push, self.cap[e])
                v = self.to[e ^ 1]
            v = t
            while v != s:
                e = via[v]
                self.cap[e] -= push
                self.cap[e ^ 1] += push
                total_cost += push * self.cost[e]
                v = self.to[e ^ 1]
            total_flow += push

    def _cheapest_path(self, s, potential):
        dist, via = [INF] * self.n, [None] * self.n
        dist[s] = 0
        heap = IndexedMinHeap()
        heap.push(s, 0)
        while heap:
            u, d = heap.pop()
            for e in self.out[u]:
                if self.cap[e] <= 0:
                    continue
                v = self.to[e]
                nd = d + self.cost[e] + potential[u] - potential[v]
                if nd < dist[v]:
                    dist[v], via[v] = nd, e
                    heap.push(v, nd)
        return dist, via
