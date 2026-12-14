from __future__ import annotations
from dataclasses import dataclass, field
from .config import GOODS, SHIP_CAP, TANK, SHIP_CLASSES


def shipped(ship) -> int:
    return sum(ship.cargo.values())


def is_docked(ship) -> bool:
    return ship.travel is None


@dataclass
class Ship:
    name: str
    cls: str = "hauler"
    cap: int = SHIP_CAP
    tank: int = TANK
    fuel: int = TANK
    speed: float = 1.0
    loc: str = "Sol"
    cargo: dict = field(default_factory=lambda: {g: 0 for g in GOODS})
    travel: dict | None = None
    upgrades: dict = field(default_factory=dict)
    plan: list = field(default_factory=list)   # [{"kind","arg","qty"}, ...]
    plan_i: int = 0                            # next step to run
    plan_blocked: str = ""                     # non-empty = paused with reason
    plan_active: bool = False                  # new: route is being executed

    @property
    def class_name(self) -> str:
        return SHIP_CLASSES.get(self.cls, {}).get("name", self.cls.title())


def make_ship(cls_key: str = "hauler", number: int = 1, loc: str = "Sol") -> Ship:
    spec = SHIP_CLASSES[cls_key]
    return Ship(name=f"{spec['name']}-{number}", cls=cls_key,
                cap=spec["cap"], tank=spec["tank"], fuel=spec["tank"],
                speed=spec["speed"], loc=loc)


@dataclass
class Contract:
    origin: str
    dest: str
    good: str
    qty: int
    pay: float
    due_t: float
    accepted_t: float | None = None
    delivered: int = 0

    @property
    def remaining(self) -> int:
        return max(0, self.qty - self.delivered)

    @property
    def progress(self) -> float:
        return self.delivered / self.qty if self.qty else 0.0

    @property
    def complete(self) -> bool:
        return self.delivered >= self.qty
