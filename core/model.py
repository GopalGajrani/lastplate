"""The things LastPlate reasons about. All times are minutes after 6 pm."""
from dataclasses import dataclass

PICKUP_MINUTES = 5
DROP_MINUTES = 3


@dataclass
class Donation:
    id: str
    site: int
    meals: int
    veg: bool
    announced: float      # when we first hear about it
    ready: float          # earliest pickup
    expiry: float         # must be delivered by this time
    name: str = ""


@dataclass
class NGO:
    id: str
    site: int
    need: int
    veg_only: bool
    opens: float
    closes: float
    name: str = ""


@dataclass
class Volunteer:
    id: str
    site: int
    capacity: int
    start: float
    end: float
    name: str = ""


@dataclass
class Shipment:
    """Some meals from one donation going to one NGO."""
    donation: Donation
    ngo: NGO
    meals: int

    @property
    def deadline(self):
        return min(self.donation.expiry, self.ngo.closes)
