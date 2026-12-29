#!/usr/bin/python
# coding: utf-8 -*-

# GNU General Public License v3.0+
# (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r"""
module: flightctl_certificate_revocation
short_description: Revoke an issued enrollment certificate
version_added: 1.9.0
author:
  - "Flight Control contributors (@flightctl)"
description:
  - Revoke the enrollment certificate represented by a CertificateSigningRequest.
options:
  name:
    description:
      - The name of the issued enrollment CertificateSigningRequest to revoke.
    type: str
    required: true
  reason:
    description:
      - The security reason for revoking the enrollment certificate.
    type: str
    required: true
extends_documentation_fragment:
  - flightctl.core.auth
requirements:
  - flightctl-client
"""

EXAMPLES = r"""
- name: Revoke an issued enrollment certificate
  flightctl.core.flightctl_certificate_revocation:
    name: device-enrollment
    reason: Device was decommissioned
"""

RETURN = r"""
result:
  description:
    - The updated CertificateSigningRequest returned by the API.
  returned: success
  type: dict
"""

try:
    from flightctl.api.certificatesigningrequest_api import CertificatesigningrequestApi
    from flightctl.exceptions import ApiException
    from flightctl.models.enrollment_certificate_revocation_request import (
        EnrollmentCertificateRevocationRequest,
    )
except ImportError:  # The client is an optional runtime dependency.
    CertificatesigningrequestApi = None

    class ApiException(Exception):
        """Placeholder when the optional client dependency is unavailable."""

    EnrollmentCertificateRevocationRequest = None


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

    if EnrollmentCertificateRevocationRequest is None:
        module.fail_json(msg="Certificate revocation requires flightctl-client 1.5 or later")
    if module.check_mode:
        module.exit_json(changed=True)

    try:
        api = CertificatesigningrequestApi(module.client)
        request = EnrollmentCertificateRevocationRequest.from_dict(
            {"reason": module.params["reason"]}
        )
        response = module.call_api(
            api.revoke_certificate_signing_request,
            module.params["name"],
            request,
        )
        module.exit_json(changed=True, result=serialize_sdk_output(response))
    except (ApiException, FlightctlException, ValueError) as exc:
        module.fail_json(msg=f"Failed to revoke certificate: {exc}")


if __name__ == "__main__":
    main()
