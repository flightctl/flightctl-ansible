#!/usr/bin/python
# coding: utf-8 -*-

# GNU General Public License v3.0+
# (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r"""
module: flightctl_device_enrollment_credential_override
short_description: Override a revoked enrollment credential flag on a device
version_added: 1.9.0
author:
  - "Flight Control contributors (@flightctl)"
description:
  - Dismiss the revoked enrollment credential flag on a device and record the reason.
options:
  name:
    description:
      - The name of the Device resource.
    type: str
    required: true
  reason:
    description:
      - The administrator's reason for dismissing the revoked credential flag.
    type: str
    required: true
extends_documentation_fragment:
  - flightctl.core.auth
requirements:
  - flightctl-client
"""

EXAMPLES = r"""
- name: Override a revoked enrollment credential flag
  flightctl.core.flightctl_device_enrollment_credential_override:
    name: device-01
    reason: Credential rotation was verified by the administrator
"""

RETURN = r"""
result:
  description:
    - The updated Device returned by the API.
  returned: success
  type: dict
"""

try:
    from flightctl.api.device_api import DeviceApi
    from flightctl.exceptions import ApiException
    from flightctl.models.device_enrollment_credential_override_request import (
        DeviceEnrollmentCredentialOverrideRequest,
    )
except ImportError:  # The client is an optional runtime dependency.
    DeviceApi = None

    class ApiException(Exception):
        """Placeholder when the optional client dependency is unavailable."""

    DeviceEnrollmentCredentialOverrideRequest = None


from ..module_utils.api_module import FlightctlAPIModule
from ..module_utils.exceptions import FlightctlException
from ..module_utils.sdk_utils import serialize_sdk_output


def main():
    module = FlightctlAPIModule(
        argument_spec=dict(
            name=dict(type="str", required=True),
            reason=dict(type="str", required=True),
        )
    )

    if DeviceEnrollmentCredentialOverrideRequest is None:
        module.fail_json(msg="Device enrollment credential override requires flightctl-client 1.5 or later")
    if module.check_mode:
        module.exit_json(changed=True)

    try:
        api = DeviceApi(module.client)
        request = DeviceEnrollmentCredentialOverrideRequest.from_dict(
            {"reason": module.params["reason"]}
        )
        response = module.call_api(
            api.override_device_enrollment_credential,
            module.params["name"],
            request,
        )
        module.exit_json(changed=True, result=serialize_sdk_output(response))
    except (ApiException, FlightctlException, ValueError) as exc:
        module.fail_json(msg=f"Failed to override enrollment credential: {exc}")


if __name__ == "__main__":
    main()
