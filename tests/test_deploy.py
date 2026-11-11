import json
from pathlib import Path

import yaml


def test_observability():
    config = yaml.safe_load(Path("compose.yaml").read_text())
    for svc in config["services"].values():
        assert all(p.startswith("127.0.0.1:") for p in svc["ports"])
    grafana = Path("deploy/grafana")
    panels = json.loads((grafana / "dashboards/nexus.json").read_text())["panels"]
    uid = yaml.safe_load((grafana / "provisioning/datasources/prometheus.yaml").read_text())[
        "datasources"
    ][0]["uid"]
    assert all(p["datasource"]["uid"] == uid for p in panels)


def test_single_writer():
    _, deployment, service = yaml.safe_load_all(Path("deploy/kubernetes.yaml").read_text())
    assert deployment["spec"]["replicas"] == 1
    assert service["spec"]["selector"] == deployment["spec"]["template"]["metadata"]["labels"]
