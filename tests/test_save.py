import pytest
from core.game import Game
from core.save import save, load


def test_roundtrip_including_rng(tmp_path):
    g = Game(seed=21)
    g.buy("food", 3)
    g.send(0, "Vega")
    g.run_for(2.0)

    path = tmp_path / "s.json"
    save(g, path)
    h = load(path)

    assert h.cash == g.cash
    assert h.t == pytest.approx(g.t)
    assert h.crew == g.crew and h.focus == g.focus
    assert h.ships[0].cargo == g.ships[0].cargo
    assert h.ships[0].travel == g.ships[0].travel
    assert h.markets == g.markets
    assert h.explored == g.explored
    assert h.offers["Sol"] == g.offers["Sol"]

    # RNG resumes identically, so the reloaded run drifts the same way
    assert [h.rng.random() for _ in range(5)] == [g.rng.random() for _ in range(5)]
