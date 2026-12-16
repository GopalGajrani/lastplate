"""Check our algorithms against brute force and a trusted library (networkx)."""
import itertools
import random

import networkx as nx
import pytest

from core.dispatcher import Dispatcher
from core.flow import MinCostFlow
from core.graph import RoadGraph
from core.heap import IndexedMinHeap
from core.matching import allowed_pairs, flow_match, nearest_first
from core.model import NGO, Donation, Shipment, Volunteer
from core.routing import Route, check, plan_routes
from core.simulator import EVENING_END, City, load_into, make_evening


def test_heap_matches_sorting_with_updates_and_removals():
    rng = random.Random(1)
    for _ in range(200):
        heap, truth = IndexedMinHeap(), {}
        for _ in range(120):
            item = rng.randrange(40)
            if rng.random() < 0.75:
                truth[item] = rng.random()
                heap.push(item, truth[item])
            elif item in truth:
                heap.remove(item)
                del truth[item]
        assert [heap.pop()[0] for _ in range(len(heap))] == sorted(truth, key=truth.get)


def test_dijkstra_matches_networkx():
    rng = random.Random(2)
    for _ in range(100):
        g, ref = RoadGraph(), nx.DiGraph()
        for i in range(25):
            g.add_node(0, 0)
            ref.add_node(i)
        for _ in range(70):
            u, v, w = rng.randrange(25), rng.randrange(25), rng.randrange(0, 20)
            g.add_edge(u, v, w)
            ref.add_edge(u, v, weight=min(w, ref.get_edge_data(u, v, {"weight": w})["weight"]))
        assert g.dijkstra(0)[0] == nx.single_source_dijkstra_path_length(ref, 0)


def test_min_cost_flow_matches_networkx():
    rng = random.Random(3)
    for _ in range(300):
        n = rng.randrange(4, 10)
        ours, ref = MinCostFlow(n), nx.DiGraph()
        ref.add_nodes_from(range(n))
        for u, v in itertools.permutations(range(n), 2):
            if rng.random() < 0.45:
                cap, cost = rng.randrange(1, 15), rng.randrange(0, 20)
                ours.add_edge(u, v, cap, cost)
                ref.add_edge(u, v, capacity=cap, weight=cost)
        best = nx.max_flow_min_cost(ref, 0, n - 1)
        flow = sum(best[0].values()) - sum(best[u].get(0, 0) for u in best)
        assert ours.solve(0, n - 1) == (flow, nx.cost_of_flow(ref, best))


def hotel_example():
    """A can reach X and Y in time. B can only reach X."""
    food = [Donation("A", 0, 50, True, 0, 0, 60), Donation("B", 1, 50, True, 0, 0, 61)]
    ngos = [NGO("X", 2, 50, False, 0, 300), NGO("Y", 3, 50, False, 0, 300)]
    pairs = {("A", "X"): 5, ("A", "Y"): 10, ("B", "X"): 8}
    return food, ngos, {"A": 50, "B": 50}, {"X": 50, "Y": 50}, pairs


def test_hotel_example_nearest_wastes_half_and_flow_saves_all():
    assert sum(s.meals for s in nearest_first(*hotel_example())) == 50
    assert sum(s.meals for s in flow_match(*hotel_example())) == 100


def test_flow_never_matches_fewer_meals_than_nearest():
    city = City()
    for seed in range(40):
        e = make_evening(city, seed)
        supply, need = {d.id: d.meals for d in e.donations}, {n.id: n.need for n in e.ngos}
        pairs = allowed_pairs(e.donations, e.ngos, [(v.site, v.start) for v in e.volunteers],
                              city.travel, 0, set())
        a, b = (sum(s.meals for s in m(e.donations, e.ngos, supply, need, pairs))
                for m in (nearest_first, flow_match))
        assert b >= a


def brute_force_route(route, shipments, travel):
    from core.routing import Stop
    stops = [Stop(k, s) for s in shipments for k in ("pick", "drop")]
    costs = (check(route, list(p), travel) for p in itertools.permutations(stops))
    return min((c for c in costs if c is not None), default=None)


def test_routing_is_valid_and_close_to_perfect_on_tiny_cases():
    rng, ours_total, best_total = random.Random(4), 0, 0
    for _ in range(40):
        pts = [(rng.random() * 30, rng.random() * 30) for _ in range(7)]
        travel = lambda a, b: ((pts[a][0] - pts[b][0]) ** 2 + (pts[a][1] - pts[b][1]) ** 2) ** .5
        ships = [Shipment(Donation(f"D{i}", 1 + i, 10, True, 0, 0, 400),
                          NGO(f"N{i}", 4 + i, 10, False, 0, 400), 10) for i in range(3)]
        route = Route(Volunteer("V", 0, 30, 0, 500), 0, 0)
        assert plan_routes([route], ships, travel) == []
        ours_total += check(route, route.stops, travel)
        best_total += brute_force_route(route, ships, travel)
    assert best_total <= ours_total <= 1.10 * best_total


@pytest.mark.parametrize("method", ["nearest", "flow", "lastplate"])
def test_live_evenings_obey_every_rule(method):
    city = City()
    for seed in range(25):
        e = make_evening(city, seed, cancel_rate=0.3)
        live = load_into(Dispatcher(e.ngos, e.volunteers, city.travel, method), e)
        carried, real_stop = {}, live._do_stop

        def watched(route, stop, live=live, real=real_stop):
            s = stop.shipment
            assert s.donation.veg or not s.ngo.veg_only
            arrive = route.free_at + live.travel(route.site, stop.site)
            if stop.kind == "drop":
                assert arrive <= s.deadline + 1e-9
            real(route, stop)
            assert sum(x.meals for x in route.onboard) <= route.volunteer.capacity
            assert route.free_at <= route.volunteer.end + 1e-9
        live._do_stop = watched
        live.run_until(EVENING_END + 400)
        assert live.offered == sum(d.meals for d in e.donations)
        assert live.delivered + live.wasted == live.offered          # no meal vanishes
        assert all(live.received[n.id] <= n.need for n in e.ngos)
