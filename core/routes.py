from __future__ import annotations
from collections import deque

from .config import SYSTEMS, LANES


def step(kind: str, arg: str = "", qty: int = 0) -> dict:
    return {"kind": kind, "arg": arg, "qty": int(qty)}


def _adjacency():
    adj = {s: [] for s in SYSTEMS}
    for a, b in LANES:
        adj.setdefault(a, []).append(b)
        adj.setdefault(b, []).append(a)
    return adj


def lane_path(origin: str, dest: str):
    """Shortest lane-connected path origin..dest (inclusive). [] if none."""
    if origin == dest:
        return [origin]
    adj = _adjacency()
    prev = {origin: None}
    q = deque([origin])
    while q:
        cur = q.popleft()
        for nb in adj.get(cur, []):
            if nb in prev:
                continue
            prev[nb] = cur
            if nb == dest:
                path = []
                node = dest
                while node is not None:
                    path.append(node)
                    node = prev[node]
                return path[::-1]
            q.append(nb)
    return []


def go_steps(origin: str, dest: str, via_lanes: bool = True):
    """One 'go' as cheap lane hops, or a single direct (uncharted) jump."""
    if not via_lanes or origin == dest:
        return [step("go", dest)]
    path = lane_path(origin, dest) or [origin, dest]
    return [step("go", p) for p in path[1:]]
