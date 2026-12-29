#!/usr/bin/python
# coding: utf-8 -*-

# GNU General Public License v3.0+
# (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r"""
module: flightctl_device_logs_info
short_description: Retrieve logs from a device
version_added: 1.9.0
author:
  - "Flight Control contributors (@flightctl)"
description:
  - Retrieve journal or file logs from a Device through the Flight Control API.
  - The API returns newline-delimited JSON records, which this module exposes as a list.
options:
  name:
    description:
      - The name of the Device resource.
    type: str
    required: true
  source:
    description:
      - The log source to read.
    type: str
    choices:
      - journal
      - file
    required: true
  units:
    description:
      - Systemd unit names or wildcard patterns to filter journal entries.
    type: list
    elements: str
  priority:
    description:
      - Lowest syslog severity to return for journal logs.
    type: str
  boot:
    description:
      - Journal boot selector.
    type: str
    choices: [current, previous]
  path:
    description:
      - Absolute path of the file to read when source is file.
    type: str
  follow:
    description:
      - Collect new log content until the stream ends. Incompatible with O(line_offset) when enabled.
    type: bool
  tail_lines:
    description:
      - Maximum number of rendered content lines to return from the end.
    type: int
  line_offset:
    description:
      - Offset in rendered content lines.
    type: int
  since_seconds:
    description:
      - Return journal entries from the last N seconds.
    type: int
  since_time:
    description:
      - Inclusive RFC 3339 lower bound for journal entries.
    type: str
  until_time:
    description:
      - Inclusive RFC 3339 upper bound for journal entries.
    type: str
extends_documentation_fragment:
  - flightctl.core.auth
requirements:
  - flightctl-client
"""

EXAMPLES = r"""
- name: Get the latest service logs from a device
  flightctl.core.flightctl_device_logs_info:
    name: device-01
    source: journal
    units:
      - flightctl-agent.service
    tail_lines: 100

- name: Read a device log file
  flightctl.core.flightctl_device_logs_info:
    name: device-01
    source: file
    path: /var/log/messages
"""

RETURN = r"""
result:
  description:
    - The raw newline-delimited response and its parsed log records.
  returned: success
  type: dict
  contains:
    records:
      description: Parsed DeviceLogRecord objects.
      type: list
      elements: dict
    raw:
      description: The raw newline-delimited JSON response.
      type: str
"""

import json

try:
    from flightctl.api.device_api import DeviceApi
    from flightctl.exceptions import ApiException
except ImportError:  # The client is an optional runtime dependency.
    DeviceApi = None

    class ApiException(Exception):
        """Placeholder when the optional client dependency is unavailable."""


from ..module_utils.api_module import FlightctlAPIModule
from ..module_utils.exceptions import FlightctlException


def _decode_log_response(response):
    payload = getattr(response, "data", response)
    if isinstance(payload, (bytes, bytearray)):
        return bytes(payload).decode("utf-8")
    if isinstance(payload, str):
        return payload
    raise ValueError("The device logs API returned an unsupported response type")


def _parse_log_records(raw):
    records = []
    for line in raw.split("\n"):
        if line.strip():
            records.append(json.loads(line))
    return records


def main():
    module = FlightctlAPIModule(
        argument_spec=dict(
            name=dict(type="str", required=True),
            source=dict(type="str", choices=["journal", "file"], required=True),
            units=dict(type="list", elements="str"),
            priority=dict(type="str"),
            boot=dict(type="str", choices=["current", "previous"]),
            path=dict(type="str"),
            follow=dict(type="bool"),
            tail_lines=dict(type="int"),
            line_offset=dict(type="int"),
            since_seconds=dict(type="int"),
            since_time=dict(type="str"),
            until_time=dict(type="str"),
        ),
        mutually_exclusive=[("since_seconds", "since_time")],
        required_if=[("source", "file", ["path"], True)],
    )

    if module.params["source"] == "journal" and module.params.get("path"):
        module.fail_json(msg="path is only valid when source is file")
    if module.params["source"] == "file":
        for key in ("units", "priority", "boot", "since_seconds", "since_time", "until_time"):
            if module.params.get(key) is not None:
                module.fail_json(msg=f"{key} is only valid when source is journal")
    if module.params.get("follow") and module.params.get("line_offset") is not None:
        module.fail_json(msg="line_offset cannot be used when follow is true")

    try:
        api = DeviceApi(module.client)
        if not hasattr(api, "get_device_logs"):
            module.fail_json(msg="Device logs require flightctl-client 1.5 or later")
        response = module.call_api(
            api.get_device_logs,
            module.params["name"],
            module.params["source"],
            units=module.params.get("units"),
            priority=module.params.get("priority"),
            boot=module.params.get("boot"),
            path=module.params.get("path"),
            follow=module.params.get("follow"),
            tail_lines=module.params.get("tail_lines"),
            line_offset=module.params.get("line_offset"),
            since_seconds=module.params.get("since_seconds"),
            since_time=module.params.get("since_time"),
            until_time=module.params.get("until_time"),
        )
        raw = _decode_log_response(response)
        records = _parse_log_records(raw)
        result = {"records": records, "raw": raw}
        if records and "status" in records[-1]:
            status = records[-1]["status"]
            module.fail_json(msg=f"Device log stream failed ({status['code']}): {status['message']}", result=result)
        module.exit_json(changed=False, result=result)
    except (ApiException, FlightctlException, ValueError, json.JSONDecodeError) as exc:
        module.fail_json(msg=f"Failed to get device logs: {exc}")


if __name__ == "__main__":
    main()
