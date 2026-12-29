# coding: utf-8 -*-
# GNU General Public License v3.0+
# (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import (absolute_import, division, print_function)

__metaclass__ = type

from dataclasses import dataclass, field
from typing import List, Optional

from .constants import API_MAPPING, LIST_ONLY_RESOURCES, NESTED_RESOURCES, ResourceType
from .exceptions import ValidationException

try:
    from flightctl.models.enrollment_request_approval import EnrollmentRequestApproval
except ImportError:
    HAS_ENROLLMENT_DECISION_FIELDS = False
else:
    HAS_ENROLLMENT_DECISION_FIELDS = "resource_version" in EnrollmentRequestApproval.model_fields


@dataclass
class ApprovalOptions:
    resource: ResourceType
    name: str
    approved: bool
    approved_by: Optional[str] = None
    labels: Optional[dict] = None
    reason: Optional[str] = None
    resource_version: Optional[str] = None

    def __post_init__(self):
        if self.resource not in [ResourceType.CSR, ResourceType.ENROLLMENT]:
            raise ValidationException(f"Kind {self.resource.value} does not support approval")
        if not self.name:
            raise ValidationException("Name must be specified")
        if self.approved is None:
            raise ValidationException("Approved must be specified")
        if self.reason is not None or self.resource_version is not None:
            if self.resource is ResourceType.CSR:
                raise ValidationException("reason and resource_version are only supported for EnrollmentRequest")
            if not HAS_ENROLLMENT_DECISION_FIELDS:
                raise ValidationException("Enrollment reason and resource_version require flightctl-client 1.5 or later")
        if self.approved and self.reason is not None:
            raise ValidationException("reason is only valid when rejecting an enrollment request")
        if self.reason is not None and len(self.reason.strip()) > 1024:
            raise ValidationException("reason must be at most 1024 characters after trimming whitespace")
        if (
            self.resource is ResourceType.ENROLLMENT and HAS_ENROLLMENT_DECISION_FIELDS
            and not self.approved and self.labels
        ):
            raise ValidationException("labels are only valid when approving an enrollment request")

    def to_request_params(self):
        params = dict(
            approved=self.approved,
        )
        if self.approved_by:
            params['approvedBy'] = self.approved_by
        if self.labels:
            params['labels'] = self.labels
        if self.reason is not None:
            params['reason'] = self.reason
        if self.resource_version is not None:
            params['resourceVersion'] = self.resource_version
        return params


@dataclass
class GetOptions:
    resource: ResourceType
    name: Optional[str] = None
    label_selector: Optional[str] = None
    field_selector: Optional[str] = None
    owner: Optional[str] = None
    fleet_name: Optional[str] = None
    catalog_name: Optional[str] = None
    deployments: bool = False
    rendered: Optional[bool] = None
    summary: Optional[bool] = None
    summary_only: Optional[bool] = None
    status_filter: List[str] = field(default_factory=list)
    limit: Optional[int] = None
    continue_token: Optional[str] = None

    def __post_init__(self):
        if not self.resource:
            raise ValidationException("Resource must be specified")
        if self.resource is ResourceType.ENROLLMENT_APPROVAL_POLICY and self.resource not in API_MAPPING:
            raise ValidationException("EnrollmentApprovalPolicy requires flightctl-client 1.5 or later")
        if self.name and self.resource in LIST_ONLY_RESOURCES:
            raise ValidationException(f"{self.resource.value} only supports listing, not fetching by name")
        if self.owner and self.resource not in [ResourceType.DEVICE, ResourceType.FLEET]:
            raise ValidationException("Owner field is only valid for Device and Fleet kinds")
        if self.rendered and self.resource is not ResourceType.DEVICE:
            raise ValidationException("Rendered field is only valid for Device kind")
        if self.fleet_name and self.resource is not ResourceType.TEMPLATE_VERSION:
            raise ValidationException("Fleet name field is only valid for TemplateVersion kind")
        if self.catalog_name and self.resource is not ResourceType.CATALOG_ITEM:
            raise ValidationException("Catalog name field is only valid for CatalogItem kind")
        if self.deployments:
            if self.resource is not ResourceType.CATALOG_ITEM:
                raise ValidationException("Deployments field is only valid for CatalogItem kind")
            if not self.catalog_name or not self.name:
                raise ValidationException("Deployments field requires catalog name and item name")
        if self.resource in NESTED_RESOURCES and not self.parent_name:
            raise ValidationException(f"{self.resource.value} requires a parent name")
        if self.summary_only:
            if self.resource is not ResourceType.DEVICE:
                raise ValidationException("Summary Only field is only valid for Device kind")
            if self.name:
                raise ValidationException("Summary Only field is not valid when fetching one Device")
        if self.summary:
            if self.resource is not ResourceType.FLEET:
                raise ValidationException("Summary field is only valid for Fleet kind")
            if not self.name:
                raise ValidationException("Summary field is only valid when fetching one Fleet")
        if self.status_filter:
            if self.resource is not ResourceType.DEVICE:
                raise ValidationException("Status filter field is only valid for Device kind")
            if self.name:
                raise ValidationException("Status filter field is not valid when fetching one Device")
        if self.resource is ResourceType.LABEL_SYNC_MAPPING:
            if self.label_selector:
                raise ValidationException("Label selector is not supported for LabelSyncMapping")
            if self.field_selector:
                raise ValidationException("Field selector is not supported for LabelSyncMapping")
        if self.label_selector and self.name:
            raise ValidationException("Label selector field is not valid when fetching one resource")
        if self.field_selector and self.name:
            raise ValidationException("Field selector field is not valid when fetching one resource")

    @property
    def parent_name(self) -> Optional[str]:
        """Returns the parent resource name for nested resources."""
        return self.fleet_name or self.catalog_name

    @property
    def request_params(self) -> dict:
        params = dict()
        if self.label_selector:
            params['label_selector'] = self.label_selector
        # API has no 'owner' query param; use field_selector (metadata.owner=Kind/name)
        field_parts = []
        if self.field_selector:
            field_parts.append(self.field_selector)
        if self.owner:
            field_parts.append(f"metadata.owner={self.owner}")
        if field_parts:
            params['field_selector'] = ",".join(field_parts)
        if self.summary:
            params['add_devices_summary'] = self.summary
        if self.summary_only:
            params['summary_only'] = self.summary_only
        if self.limit:
            params['limit'] = self.limit
        if self.continue_token:
            params['var_continue'] = self.continue_token
        if self.status_filter:
            params['status_filter'] = self.status_filter
        return params
