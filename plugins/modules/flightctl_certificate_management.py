#!/usr/bin/python
# coding: utf-8 -*-

# GNU General Public License v3.0+
# (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import (absolute_import, division, print_function)

__metaclass__ = type

DOCUMENTATION = r"""
module: flightctl_certificate_management
short_description: Manage approving or denying certificate signing or enrollment requests
version_added: 0.1.0
author:
  - "Dakota Crowder (@dakcrowder)"
description:
  - Manage approving or denying certificate signing or enrollment requests for Flight Control.
options:
  kind:
    description:
      - Use to specify an object model.
    type: str
    required: True
  name:
    description:
      - Use to specify a name corresponding to the resource kind.
    type: str
  approved:
    description:
      - Indicates if the request should be approved (if True) or denied (if False).
    type: bool
    required: True
  approved_by:
    description:
      - Name of the approver.
    type: str
  labels:
    description:
      - Labels that will be applied on approval.
    type: dict
  reason:
    description:
      - Reason recorded when rejecting an EnrollmentRequest. Requires Flight Control and flightctl-client 1.5 or later.
      - The server accepts up to 1024 characters after trimming whitespace and records C(Manually rejected) when the reason is omitted or blank.
    type: str
    version_added: 1.9.0
  resource_version:
    description:
      - Expected C(metadata.resourceVersion) of the EnrollmentRequest. Requires Flight Control and flightctl-client 1.5 or later.
      - Required to approve a manually rejected request. For a pending request the server checks this value before applying the decision.
    type: str
    version_added: 1.9.0
extends_documentation_fragment:
  - flightctl.core.auth
requirements:
  - jsonschema
  - PyYAML
  - flightctl-client
"""


EXAMPLES = r"""
- name: Approve an enrollment request
  flightctl.core.flightctl_certificate_management:
    kind: EnrollmentRequest
    name: device-01
    approved: true
    approved_by: ExampleUser
    labels:
      some_label: label_value

- name: Deny an enrollment request
  flightctl.core.flightctl_certificate_management:
    kind: EnrollmentRequest
    name: device-01
    approved: false
    reason: Device serial number does not match the enrollment record

- name: Approve a previously rejected request at the version reviewed by the operator
  flightctl.core.flightctl_certificate_management:
    kind: EnrollmentRequest
    name: device-01
    approved: true
    resource_version: "{{ reviewed_resource_version }}"

- name: Approve a certificate signing request
  flightctl.core.flightctl_certificate_management:
    kind: CertificateSigningRequest
    name: device-01
    approved: true
    labels:
      some_label: label_value
"""


from ..module_utils.api_module import FlightctlAPIModule
from ..module_utils.exceptions import FlightctlException
from ..module_utils.runner import perform_approval


def main():
    # Any additional arguments that are not fields of the item can be added here
    argument_spec = dict(
        kind=dict(required=True),
        name=dict(type="str"),
        approved=dict(type="bool", required=True),
        approved_by=dict(type="str"),
        labels=dict(type="dict"),
        reason={"type": "str"},
        resource_version={"type": "str"},
    )
    module = FlightctlAPIModule(
        argument_spec=argument_spec,
    )
    try:
        perform_approval(module)
    except FlightctlException as e:
        module.fail_json(msg=f"Failed certificate action: {e}")


if __name__ == "__main__":
    main()
