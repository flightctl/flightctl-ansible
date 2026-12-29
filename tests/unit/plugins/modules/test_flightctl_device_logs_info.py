from unittest.mock import MagicMock, patch

import pytest

MODULE_PATH = "plugins.modules.flightctl_device_logs_info"
API_CLASS = f"{MODULE_PATH}.DeviceApi"
MODULE_CLASS = f"{MODULE_PATH}.FlightctlAPIModule"


def _mock_module(source="journal"):
    module = MagicMock()
    module.params = {
        "name": "device-1",
        "source": source,
        "units": ["flightctl-agent.service"],
        "priority": "warning",
        "boot": None,
        "path": None,
        "follow": False,
        "tail_lines": 20,
        "line_offset": None,
        "since_seconds": 60,
        "since_time": None,
        "until_time": None,
    }
    module.check_mode = False
    module.client = MagicMock()
    module.exit_json.side_effect = SystemExit(0)
    module.fail_json.side_effect = SystemExit(1)
    return module


def test_device_logs_info_parses_newline_delimited_records():
    module = _mock_module()
    api = MagicMock()
    module.call_api.return_value = (
        b'{"content":"line one\\n"}\n{"truncated":true}\n'
    )

    with patch(MODULE_CLASS, return_value=module), patch(API_CLASS, return_value=api):
        from plugins.modules.flightctl_device_logs_info import main

        with pytest.raises(SystemExit):
            main()

    module.call_api.assert_called_once_with(
        api.get_device_logs,
        "device-1",
        "journal",
        units=["flightctl-agent.service"],
        priority="warning",
        boot=None,
        path=None,
        follow=False,
        tail_lines=20,
        line_offset=None,
        since_seconds=60,
        since_time=None,
        until_time=None,
    )
    module.exit_json.assert_called_once_with(
        changed=False,
        result={
            "records": [{"content": "line one\n"}, {"truncated": True}],
            "raw": '{"content":"line one\\n"}\n{"truncated":true}\n',
        },
    )


def test_device_logs_info_rejects_path_for_journal_source():
    module = _mock_module()
    module.params["path"] = "/var/log/messages"

    with patch(MODULE_CLASS, return_value=module), patch(API_CLASS) as api_class:
        from plugins.modules.flightctl_device_logs_info import main

        with pytest.raises(SystemExit):
            main()

    api_class.assert_not_called()
    module.call_api.assert_not_called()
    module.fail_json.assert_called_once_with(msg="path is only valid when source is file")
