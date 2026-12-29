#!/usr/bin/python
# coding: utf-8 -*-

# GNU General Public License v3.0+
# (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r"""
module: flightctl_resource_info
short_description: Get information about Flight Control resources
version_added: 0.1.0
author:
  - "Alina Buzachis (@alinabuzachis)"
description:
  - Get information about Flight Control resources.
  - Device and rendered-resource responses automatically preserve the additive
    v1.4 fields, including delta status, system information, GPU/KVM details,
    OS mode, image digests, and delta image hints.
  - These response fields are read-only. Use them with this info module rather
    than including them in a desired-state resource definition.
  - v1.4 repository placement, catalog compatibility, event reasons/details,
    and vulnerability source fields are preserved in returned API objects.
  - Device responses expose config resources, enrollment credentials, update context, and device-log capabilities when reported by the server.
    In Flight Control 1.5, C(spec.configResources) on a rendered Device contains registry connection settings and scoped pull access.
  - Read C(status.agentStatusVersion) and C(status.systemInfo) on Devices, C(status.rejection) on EnrollmentRequests,
    and C(status.issuedAt) and C(status.revocation) on CertificateSigningRequests.
  - EnrollmentApprovalPolicy resources are available with the v1.5 API client.
options:
  kind:
    description:
      - Use to specify an object model.
    type: str
    required: True
  name:
    description:
      - Use to specify an object name.
    type: str
  fleet_name:
    description:
      - Use to specify a fleet name that owns the associated resources. Only applicable when O(kind=TemplateVersion).
    type: str
  catalog_name:
    description:
      - Use to specify a catalog name that owns the associated resources. Only applicable when O(kind=CatalogItem).
    type: str
  deployments:
    description:
      - Return deployments for a CatalogItem. Requires O(kind=CatalogItem), O(catalog_name), and O(name).
    type: bool
  label_selector:
    description:
      - A selector to restrict the list of returned objects by their labels.
        Accepts a a comma-separated list of key1=value1,key2=value2
      - This option is not supported when O(kind=LabelSyncMapping).
    type: str
  field_selector:
    description:
      - A selector to filter based on object fields.  Accepts a a comma-separated list of V(key1=value1,key2=value2)
      - This option is not supported when O(kind=LabelSyncMapping).
      - With API 1.5, use C(status.updateStage) on Devices or C(enrollmentCredential) on CertificateSigningRequests.
    type: str
  owner:
    description:
      - Filter results by owner, specified in kind/name format.
    type: str
  rendered:
    description:
      - Return the rendered device configuration that is presented to the device.  Only applicable when O(kind=Device).
    type: bool
  summary:
    description:
      - Return aggregate summary info for devices within a fleet.  Only applicable when O(kind=Fleet).
    type: bool
  summary_only:
    description:
      - Return only the summary info for devices. Only the O(owner) and
        O(label_selector) parameters are supported. Only applicable when
        O(kind=Device).
    type: bool
  status_filter:
    description:
      - A filter to restrict the list of devices by the value of the filtered
        status key. Only applicable when O(kind=Device).
    type: list
    elements: str
    default: []
  limit:
    description:
      - Maximum number of resources returned.  Only applicable when querying lists of resources.
    type: int
  continue_token:
    description:
      - Use to retrieve the next set of available objects.
    type: str
extends_documentation_fragment:
  - flightctl.core.auth
requirements:
  - jsonschema
  - PyYAML
  - flightctl-client
"""


EXAMPLES = r"""
- name: Get all devices
  flightctl.core.flightctl_resource_info:
    kind: Device

- name: Get all fleets
  flightctl.core.flightctl_resource_info:
    kind: Fleet

- name: Get information about a specific device
  flightctl.core.flightctl_resource_info:
    kind: Device
    name: "Example"

- name: Get information about a specific device using label_selector
  flightctl.core.flightctl_resource_info:
    kind: Device
    label_selector: "machine_type=forklift"

- name: Get devices with a specific owner
  flightctl.core.flightctl_resource_info:
    kind: Device
    owner: "Fleet/SomeFleet"

- name: Get devices filtered by status
  flightctl.core.flightctl_resource_info:
    kind: Device
    status_filter: ['updated.status=OutOfDate']

- name: Get devices staging or applying an update
  flightctl.core.flightctl_resource_info:
    kind: Device
    field_selector: "status.updateStage in (Staged,Applying)"

- name: List certificate signing requests for enrollment credentials
  flightctl.core.flightctl_resource_info:
    kind: CertificateSigningRequest
    field_selector: "enrollmentCredential=true"

- name: Get all template versions for a specific fleet
  flightctl.core.flightctl_resource_info:
    kind: TemplateVersion
    fleet_name: test_fleet

- name: Get deployments for a CatalogItem
  flightctl.core.flightctl_resource_info:
    kind: CatalogItem
    catalog_name: my-catalog
    name: my-item
    deployments: true

- name: Inspect v1.4 device and rendered OS information
  flightctl.core.flightctl_resource_info:
    kind: Device
    name: "Example"
    rendered: true

- name: Inspect repository placement and delta storage settings
  flightctl.core.flightctl_resource_info:
    kind: Repository
    name: delta-repository

- name: List v1.4 delta and enrollment-hook events
  flightctl.core.flightctl_resource_info:
    kind: Event

- name: Inspect catalog compatibility requirements
  flightctl.core.flightctl_resource_info:
    kind: CatalogItem
    catalog_name: edge-catalog
    name: edge-agent

- name: Inspect enrollment approval policies
  flightctl.core.flightctl_resource_info:
    kind: EnrollmentApprovalPolicy
"""


RETURN = r"""
result:
  description:
    - The list response containing the object(s) that exist and relevant metadata.
  returned: sucess
  type: complex
  contains:
    data:
      description:
        - The object(s) that exists.
      returned: success
      type: list
      elements: dict
      contains:
        apiVersion:
          description: The versioned schema of this representation of an object.
          returned: success
          type: str
        kind:
          description: Object model.
          returned: success
          type: str
        metadata:
          description: Object metadata.
          returned: success
          type: dict
        spec:
          description: Specific attributes of the object.
          returned: success
          type: dict
        status:
          description: Current status details for the object.
          returned: success
          type: dict
    metadata:
      description:
        - Request metadata for requesting additional resources from list endpoints.
      type: dict
      returned: When C(name) is not used, or when C(deployments=true), and a list of objects is fetched
      contains:
        continue:
          description: >-
            An opaque token used to issue another request to the endpoint that
            served a list to retrieve the next set of available objects.
          returned: When the total number of items queried is greater than C(limit) or the default limit.
          type: str
        remainingItemCount:
          description: The number of subsequent items in the list which are not included in this list response.
          returned: When the total number of items queried is greater than C(limit) or the default limit.
          type: int
    summary:
      description:
        - A summary rollup of queried objects
      returned: When O(summary_only=true)
      type: dict
"""


from ..module_utils.api_module import FlightctlAPIModule
from ..module_utils.constants import ResourceType
from ..module_utils.exceptions import FlightctlException, ValidationException
from ..module_utils.options import GetOptions


def main():
    # Any additional arguments that are not fields of the item can be added here
    argument_spec = dict(
        kind=dict(required=True),
        name=dict(type="str"),
        label_selector=dict(type="str"),
        field_selector=dict(type="str"),
        fleet_name=dict(type="str"),
        catalog_name=dict(type="str"),
        deployments=dict(type="bool"),
        owner=dict(type="str"),
        rendered=dict(type="bool"),
        summary=dict(type="bool"),
        summary_only=dict(type="bool"),
        status_filter=dict(type="list", elements="str", default=[]),
        limit=dict(type="int"),
        continue_token=dict(type="str", no_log=True),
    )

    module = FlightctlAPIModule(
        argument_spec=argument_spec,
    )

    try:
        try:
            resource = ResourceType(module.params.get("kind"))
        except (TypeError, ValueError):
            raise ValidationException(f"Invalid Kind {module.params.get('kind')}")

        options = GetOptions(
            resource=resource,
            name=module.params.get("name"),
            label_selector=module.params.get("label_selector"),
            field_selector=module.params.get("field_selector"),
            fleet_name=module.params.get("fleet_name"),
            catalog_name=module.params.get("catalog_name"),
            deployments=module.params.get("deployments"),
            owner=module.params.get("owner"),
            rendered=module.params.get("rendered"),
            summary=module.params.get("summary"),
            summary_only=module.params.get("summary_only"),
            status_filter=module.params.get("status_filter"),
            limit=module.params.get("limit"),
            continue_token=module.params.get("continue_token"),
        )

        # Attempt to look up resource based on the provided name
        result = module.get_one_or_many(options)
    except FlightctlException as e:
        module.fail_json(msg=f"Failed to get resource: {e}")

    module.exit_json(result=result.to_dict())


if __name__ == "__main__":
    main()
