from pathlib import Path

import yaml


def test_certificate_management_csr_tasks_do_not_log_private_key_material():
    target = Path(__file__).parents[1] / (
        "integration/targets/flightctl_certificate_management/tasks/generate-csr.yml"
    )

    with target.open() as file:
        tasks = yaml.safe_load(file)

    assert tasks[0]["no_log"] is True
    assert tasks[1]["no_log"] is True
