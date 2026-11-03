import pytest

from nexus_ai.calibrate import Trial, fit, lower_bound
from nexus_ai.schema import Policy


def test_fit(tmp_path):
    p = Policy.load()
    trials = [
        Trial(task="math", route=r.name, ms=i + 1, correct=True)
        for i in range(20)
        for r in p.routes
    ]
    f = fit(p, trials)
    assert 0.83 < f.routes[0].quality["math"] < 0.85
    assert f.routes[0].quality["code"] == 0 and p.routes[0].quality["code"] > 0
    assert lower_bound(0, 0) == 0
    with pytest.raises(ValueError):
        fit(p, [])
    path = tmp_path / "fitted.json"
    path.write_text(f.model_dump_json())
    assert Policy.load(str(path)) == f
