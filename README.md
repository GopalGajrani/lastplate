# LastPlate

Leftover food from kitchens and events has to reach an NGO before it spoils. LastPlate decides **who gets which
food, which volunteer carries it, and in what order**, and re-plans when food appears or a volunteer cancels.

The algorithms use only the Python standard library. Roads are real Delhi roads from OpenStreetMap.

## Run it

```
python server.py            # live map at http://localhost:8000
python experiments.py       # the results table below
python ablation.py          # which part helps
pip install -r requirements-dev.txt
python -m pytest            # tests
```

## How it works

1. **Travel times:** Dijkstra with an indexed binary heap on a 29,070-node road network.
2. **Matching:** min-cost max-flow sends food to NGOs, respecting need, diet, opening hours and expiry.
3. **Routing:** pickups and drops are inserted where they add least driving, then improved with 2-opt and by
   moving deliveries between volunteers.
4. **Choosing:** several complete plans are built, from both flow and nearest-first matching. The one that delivers
   most meals within every limit is kept.
5. **Live changes:** events come from a priority queue. Trips already started are finished; the rest is re-planned.

## Results

200 simulated evenings per row, none used during design. Figures are meals delivered out of meals offered.

| Setting | Nearest-first | Nearest+ | LastPlate | Gain over nearest-first (95% range) | Evenings better / worse | Ceiling |
|---|---|---|---|---|---|---|
| 4 volunteers | 67.6% | 70.4% | **71.3%** | +5.5% (+4.5 to +6.6) | 143 / 28 | 95.3% |
| 8 volunteers (default) | 80.7% | 82.0% | **82.9%** | +2.6% (+2.0 to +3.3) | 119 / 25 | 95.3% |
| 16 volunteers | 86.0% | 86.4% | **87.1%** | +1.2% (+0.9 to +1.6) | 60 / 15 | 95.3% |
| 6 NGOs | 60.7% | 61.0% | **61.4%** | +1.2% (+0.7 to +1.7) | 44 / 7 | 64.7% |
| 16 NGOs | 89.1% | 91.1% | **91.2%** | +2.4% (+1.8 to +3.0) | 92 / 18 | 100.0% |
| 30% cancel | 77.8% | 79.3% | **80.0%** | +2.8% (+2.0 to +3.7) | 118 / 40 | 95.3% |

- **Nearest-first** sends the most urgent food to the nearest NGO with space. It uses the same router as LastPlate.
- **Nearest+** also tries two routing orders. The step from here to LastPlate is what the flow plans add.
- **Ceiling** assumes perfect knowledge of the evening and unlimited vehicles, so it usually cannot be reached.

## The version that failed

The first version used the maximum-flow matching directly and penalised uneven sharing. With 4 volunteers it
delivered **16% fewer** meals than nearest-first over 40 evenings. The flow assumed unlimited vehicles, so it chose
long, scattered trips that volunteers had no time to drive.

The fix was to judge plans only by meals that can really be delivered. A remove-and-rebuild search was also tried.
It was slower and gave no reliable gain, so it was removed.

## Limits

- **Donations, needs, volunteers and cancellations are simulated.** Only roads and map locations are real. Kitchens
  and NGOs have neutral labels, because the real places did not take part.
- Driving speeds are assumed by road type. There is no live traffic.
- The complete plan is not guaranteed to be optimal.
- LastPlate gives no fairness guarantee. Sharing was only slightly more even than nearest-first in these tests.
- Expiry times here are invented. Real use would need proper food-safety rules.

## Data

`prepare_data.py` builds `data/` from OpenStreetMap exports. Map data © OpenStreetMap contributors, available under
the [Open Database License](https://www.openstreetmap.org/copyright).
