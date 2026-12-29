from pathlib import Path

import pytest
import yaml
from jinja2 import Environment, StrictUndefined


@pytest.mark.parametrize("scenario", ["devices", "fleets"])
def test_resource_info_cleanup_uses_only_devices_allocated_to_this_run(scenario):
    tasks = (
        Path(__file__).parents[1] / "integration/targets/flightctl_resource_info/tasks"
    )
    block = yaml.safe_load((tasks / f"{scenario}.yml").read_text())[0]
    jinja = Environment(undefined=StrictUndefined)
    variables = {"resource_info_run_id": "a1b2c3"}
    for key, value in block["vars"].items():
        if isinstance(value, str):
            variables[key] = jinja.from_string(value).render(variables)
    allocated = [
        jinja.from_string(name).render(variables)
        for name in block["vars"]["test_devices"]
    ]
    assert len(set(allocated)) == 3
    assert all(variables["resource_info_run_id"] in name for name in allocated)

    cleanup = [
        task
        for task in block["always"]
        if task.get("flightctl.core.flightctl_resource", {}).get("kind") == "Device"
    ]
    assert len(cleanup) == 1
    assert cleanup[0]["loop"] == "{{ test_devices }}"
    assert cleanup[0]["flightctl.core.flightctl_resource"]["name"] == "{{ item }}"
