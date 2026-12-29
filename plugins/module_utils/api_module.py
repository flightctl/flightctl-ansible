# coding: utf-8 -*-
# GNU General Public License v3.0+
# (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

import importlib
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Protocol, Tuple, Union, cast

from .constants import API_MAPPING, NESTED_RESOURCES, ResourceType
from .core import FlightctlModule
from .exceptions import FlightctlApiException, FlightctlException
from .oidc_auth import oidc_password_grant
from .options import ApprovalOptions, GetOptions
from .sdk_utils import (
    is_pydantic_validation_error,
    normalize_sdk_output,
    raw_response_to_dict,
    serialize_sdk_output,
)
from .utils import diff_dicts, get_patch, json_patch

try:
    from flightctl.api.certificatesigningrequest_api import CertificatesigningrequestApi
    from flightctl.api.enrollmentrequest_api import EnrollmentrequestApi
    from flightctl.api_client import ApiClient
    from flightctl.configuration import Configuration
    from flightctl.exceptions import ApiException
    from flightctl.models.certificate_signing_request_status import (
        CertificateSigningRequestStatus,
    )
    from flightctl.models.condition import Condition
    from flightctl.models.condition_status import ConditionStatus
    from flightctl.models.condition_type import ConditionType
    from flightctl.models.device_decommission import DeviceDecommission
    from flightctl.models.device_decommission_target_type import (
        DeviceDecommissionTargetType,
    )
    from flightctl.models.enrollment_request_approval import EnrollmentRequestApproval
    from flightctl.models.list_meta import ListMeta
    from flightctl.models.oci_repo_spec import OciRepoSpec
    from flightctl.models.update_schedule import UpdateSchedule
    from flightctl.v1alpha1.api_client import ApiClient as V1Alpha1ApiClient
    from flightctl.v1alpha1.configuration import Configuration as V1Alpha1Configuration

except ImportError as imp_exc:
    ListMeta = None
    CLIENT_IMPORT_ERROR = imp_exc
else:
    CLIENT_IMPORT_ERROR = None


def _resolve_for_version(api_version: str, submodule: str, class_name: str):
    """Resolve a version-specific class from the flightctl client library.

    Maps an API version string (e.g. ``"v1beta1"``, ``"v1alpha1"``) to the
    correct client package and imports ``<class_name>`` from ``<submodule>``.
    """
    pkg = "flightctl" if api_version == "v1beta1" else f"flightctl.{api_version}"
    mod = importlib.import_module(f"{pkg}.{submodule}")
    return getattr(mod, class_name)


class ResourceProtocol(Protocol):
    def to_dict(self) -> Dict[str, Any]:
        return {}


class ListProtocol(Protocol):
    items: List[ResourceProtocol]
    metadata: ListMeta
    summary: Optional[Any] = None

    def to_dict(self) -> Dict[str, Any]:
        return {}


def validate_resource_definition(
    resource: ResourceType, definition: Dict[str, Any]
) -> None:
    spec = definition.get("spec")
    if resource is ResourceType.FLEET and isinstance(spec, dict):
        template = spec.get("template")
        spec = template.get("spec") if isinstance(template, dict) else None
    if not isinstance(spec, dict):
        return
    if resource is ResourceType.REPOSITORY:
        if spec.get("repository") is not None and spec.get("namespace") is not None:
            raise ValueError("Repository spec.repository and spec.namespace are mutually exclusive")
        if "devicePullAccess" in spec and "device_pull_access" not in OciRepoSpec.model_fields:
            raise ValueError("devicePullAccess requires flightctl-client 1.5 or later")
    if resource in (ResourceType.DEVICE, ResourceType.FLEET):
        if "firmware" in spec:
            path = (
                "spec.template.spec.firmware"
                if resource is ResourceType.FLEET
                else "spec.firmware"
            )
            raise ValueError(f"The public Flight Control 1.5 API does not support {path}")
        if spec.get("configResources") is not None:
            raise ValueError(
                "configResources is rendered by the server and cannot be set in a resource definition"
            )
        policy = spec.get("updatePolicy")
        if isinstance(policy, dict) and "one_time_windows" not in UpdateSchedule.model_fields:
            for key in ("downloadSchedule", "updateSchedule"):
                schedule = policy.get(key)
                if isinstance(schedule, dict) and "oneTimeWindows" in schedule:
                    raise ValueError("oneTimeWindows requires flightctl-client 1.5 or later")


@dataclass
class ListResult:
    data: List[ResourceProtocol]
    metadata: Optional[ListMeta] = None
    summary: Optional[Any] = None

    def to_dict(self) -> Dict[str, Any]:
        res = {"data": [serialize_sdk_output(d) for d in self.data]}
        if self.metadata:
            res["metadata"] = serialize_sdk_output(self.metadata)
        if self.summary:
            res["summary"] = serialize_sdk_output(self.summary)
        return normalize_sdk_output(res)


@dataclass
class RawResource:
    """Wraps a raw JSON dict so it satisfies the ``ResourceProtocol.to_dict()`` interface.

    Used as a fallback when the client SDK cannot deserialize an API response
    into its pydantic model (see ``sdk_utils.is_pydantic_validation_error``).
    """

    raw: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        return self.raw


@dataclass
class RawListResponse:
    """Raw-JSON stand-in for a client SDK list response (``items``/``metadata``/``summary``).

    Mirrors the attributes ``get_one_or_many()`` reads off a list response so the
    raw-JSON fallback is a drop-in replacement for the deserialized model.
    """

    items: List[RawResource]
    metadata: Optional[RawResource] = None
    summary: Optional[RawResource] = None

    def to_dict(self) -> Dict[str, Any]:
        res: Dict[str, Any] = dict(items=[i.to_dict() for i in self.items])
        if self.metadata:
            res["metadata"] = self.metadata.to_dict()
        if self.summary:
            res["summary"] = self.summary.to_dict()
        return res


class FlightctlAPIModule(FlightctlModule):
    """
    API module for interacting with the Flightctl API.

    Inherits from FlightctlModule and provides methods to perform API requests
    like GET, POST, PATCH, and DELETE.
    """

    def __init__(
        self,
        argument_spec: Dict[str, Any],
        error_callback: Optional[Any] = None,
        warn_callback: Optional[Any] = None,
        **kwargs: Any,
    ) -> None:
        """
        Initializes the FlightctlAPIModule.

        Args:
            argument_spec (Dict[str, Any]): The argument specification for the module.
            error_callback (Optional[Any], optional): A callback function for errors.
            warn_callback (Optional[Any], optional): A callback function for warnings.
            **kwargs (Any): Additional keyword arguments.
        """
        kwargs["supports_check_mode"] = True

        super().__init__(
            argument_spec=argument_spec,
            error_callback=error_callback,
            warn_callback=warn_callback,
            **kwargs,
        )

        if CLIENT_IMPORT_ERROR:
            self.fail_json(
                msg="Flight Control client import failed",
                error=str(CLIENT_IMPORT_ERROR),
            )

        host_url = self.url.geturl().rstrip("/")
        if not host_url.endswith("/api/v1"):
            host_url = f"{host_url}/api/v1"

        client_config = Configuration(
            host=host_url,
            ssl_ca_cert=self.ca_path,
        )
        client_config.verify_ssl = self.verify_ssl

        self.set_auth()

        self.client = ApiClient(client_config)
        self._set_org_id_query_param(self.client)

        v1alpha1_config = V1Alpha1Configuration(
            host=host_url,
            ssl_ca_cert=self.ca_path,
        )
        v1alpha1_config.verify_ssl = self.verify_ssl
        self.v1alpha1_client = V1Alpha1ApiClient(v1alpha1_config)
        self._set_org_id_query_param(self.v1alpha1_client)

    def _set_org_id_query_param(self, client) -> None:
        """
        Inject the optional Flight Control org selector as a query parameter `org_id`.
        """
        if not self.organization:
            return

        org_id = str(self.organization)
        original_param_serialize = client.param_serialize

        def param_serialize_with_org_id(*args: Any, **kwargs: Any):
            query_params = kwargs.get("query_params")
            if query_params is None:
                query_params = []
                kwargs["query_params"] = query_params

            if not any(k == "org_id" for k, _v in query_params):
                query_params.append(("org_id", org_id))

            return original_param_serialize(*args, **kwargs)

        client.param_serialize = param_serialize_with_org_id

    def set_auth(self) -> None:
        """
        Sets auth headers for the underlying client based on set parameters.

        Prioritizes a set token if present on the module. When only
        username/password are provided, performs an OIDC password grant to obtain
        a Bearer token (see EDM-5200) — no HTTP Basic Auth is ever sent, matching
        the inventory plugin's behavior against OIDC-only servers.
        """
        if self.token:
            self.headers = {"Authorization": f"Bearer {self.token}"}
        elif self.username and self.password:
            base_host = self.url.geturl().rstrip("/").removesuffix("/api/v1")
            token = oidc_password_grant(
                base_host, self.username, self.password, self.verify_ssl, self.ca_path
            )
            self.headers = {"Authorization": f"Bearer {token}"}
        else:
            self.headers = None

    def call_api(
        self, api_call: Callable, *args: tuple[Any, ...], **kwargs: dict[str, Any]
    ) -> Any:
        """
        Makes a request to the api with shared args.

        Args:
            api_call (Callable): The callable function making the api request
            *args: The positional arguments that will be forwarded to api_call
            **kwargs: The keyword arguments that will be forwarded to api_call

        Returns:
            Any: The result of api_call
        """
        return api_call(
            *args,
            **kwargs,
            _headers=self.headers,
            _request_timeout=self.request_timeout,
        )

    def _get_client(self, resource: ResourceType):
        """Returns the appropriate ApiClient based on the resource's api_version."""
        api_type = API_MAPPING[resource]
        if api_type.api_version == "v1alpha1":
            return self.v1alpha1_client
        return self.client

    def get(
        self,
        options: GetOptions,
    ) -> ResourceProtocol:
        """
        Makes an get query via the API.

        Args:
            resource (ResourceType): The API Resource Type.
            name (str): The API Resource name identifier

        Returns:
            Any: The found resoruce.

        Raises:
            FlightctlException: If the approval request fails.
        """
        api_type = API_MAPPING[options.resource]
        api_instance = api_type.api(self._get_client(options.resource))

        if options.resource is ResourceType.CATALOG_ITEM and options.deployments:
            get_method = api_type.deployments
        elif options.resource is ResourceType.DEVICE and options.rendered:
            get_method = api_type.rendered
        else:
            get_method = api_type.get
        get_call = getattr(api_instance, get_method)

        not_found_exc = _resolve_for_version(
            api_type.api_version, "exceptions", "NotFoundException"
        )
        api_exc = _resolve_for_version(
            api_type.api_version, "exceptions", "ApiException"
        )

        try:
            if options.resource in NESTED_RESOURCES:
                if options.deployments:
                    return self.call_api(
                        get_call,
                        options.parent_name,
                        options.name,
                        **options.request_params,
                    )
                return self.call_api(get_call, options.parent_name, options.name)
            elif options.resource is ResourceType.FLEET:
                return self.call_api(get_call, options.name, options.summary)
            else:
                return self.call_api(get_call, options.name)
        except not_found_exc:
            return None
        except api_exc as e:
            raise FlightctlApiException(
                f"Unable to fetch {options.resource.value} - {options.name}: {e}"
            )
        except Exception as e:
            # The client SDK raises a pydantic ValidationError (not an ApiException)
            # when a valid API response cannot be deserialized into its model, e.g.
            # a device with a mount-only application volume that lacks `image`.
            # Fall back to raw JSON so the read still succeeds. See EDM-5201.
            if is_pydantic_validation_error(e):
                self.warn(
                    "Flight Control client SDK raised a pydantic validation error while "
                    f"deserializing {options.resource.value} - {options.name}; "
                    f"falling back to raw JSON deserialization: {e}"
                )
                return self._get_raw(api_instance, get_method, options)
            raise

    def _get_raw(
        self, api_instance: Any, get_method: str, options: GetOptions
    ) -> Union[RawListResponse, RawResource]:
        """Fetch a single resource as raw JSON, bypassing SDK pydantic deserialization.

        Retries the request against the SDK's ``*_without_preload_content`` variant,
        which returns the raw HTTP response instead of a pydantic model.
        """
        raw_call = getattr(api_instance, f"{get_method}_without_preload_content")
        try:
            if options.resource in NESTED_RESOURCES:
                if options.deployments:
                    response = self.call_api(
                        raw_call,
                        options.parent_name,
                        options.name,
                        **options.request_params,
                    )
                else:
                    response = self.call_api(
                        raw_call, options.parent_name, options.name
                    )
            elif options.resource is ResourceType.FLEET:
                response = self.call_api(raw_call, options.name, options.summary)
            else:
                response = self.call_api(raw_call, options.name)
        except Exception as e:
            raise FlightctlApiException(
                f"Unable to fetch {options.resource.value} - {options.name}: {e}"
            )
        data = raw_response_to_dict(response)
        if options.deployments:
            metadata = data.get("metadata")
            return RawListResponse(
                items=[RawResource(item) for item in data.get("items", [])],
                metadata=RawResource(metadata) if metadata else None,
            )
        return RawResource(data)

    def list(self, options: GetOptions) -> ListProtocol:
        """
        Makes an list query via the API.

        Args:
            resource (ResourceType): The API Resource Type.

        Returns:
            ListResponse: Response continaing the list of resources or an empty list if no resources are found.

        Raises:
            FlightctlException: If the approval request fails.
        """
        api_type = API_MAPPING[options.resource]
        api_instance = api_type.api(self._get_client(options.resource))
        list_call = getattr(api_instance, api_type.list)
        api_exc = _resolve_for_version(
            api_type.api_version, "exceptions", "ApiException"
        )

        try:
            if options.resource in NESTED_RESOURCES:
                return self.call_api(
                    list_call, options.parent_name, **options.request_params
                )
            else:
                return self.call_api(list_call, **options.request_params)
        except api_exc as e:
            raise FlightctlApiException(f"Unable to list {options.resource.value}: {e}")
        except Exception as e:
            # See the comment in get(): the SDK raises a pydantic ValidationError
            # (not an ApiException) when a list response cannot be deserialized.
            # Fall back to raw JSON. See EDM-5201.
            if is_pydantic_validation_error(e):
                self.warn(
                    "Flight Control client SDK raised a pydantic validation error while "
                    f"deserializing the {options.resource.value} list; "
                    f"falling back to raw JSON deserialization: {e}"
                )
                return self._list_raw(api_instance, api_type.list, options)
            raise

    def _list_raw(
        self, api_instance: Any, list_method: str, options: GetOptions
    ) -> RawListResponse:
        """List resources as raw JSON, bypassing SDK pydantic deserialization.

        Retries the request against the SDK's ``*_without_preload_content`` variant
        and wraps the payload so it exposes the ``items``/``metadata``/``summary``
        interface ``get_one_or_many()`` expects.
        """
        raw_call = getattr(api_instance, f"{list_method}_without_preload_content")
        try:
            if options.resource in NESTED_RESOURCES:
                response = self.call_api(
                    raw_call, options.parent_name, **options.request_params
                )
            else:
                response = self.call_api(raw_call, **options.request_params)
        except Exception as e:
            raise FlightctlApiException(f"Unable to list {options.resource.value}: {e}")

        data = raw_response_to_dict(response)
        metadata = data.get("metadata")
        summary = data.get("summary")
        return RawListResponse(
            items=[RawResource(item) for item in data.get("items", [])],
            metadata=RawResource(metadata) if metadata else None,
            summary=RawResource(summary) if summary else None,
        )

    def get_one_or_many(
        self,
        options: GetOptions,
    ) -> ListResult:
        """
        Retrieves one or many resources from the API.

        Args:
            resource (ResourceType): The API Resource Type.
            name (Optional[str], optional): The resource name.
            kwargs (Any): Additional query parameters for the request.

        Returns:
            Response: The resource or list response for the queried resources.

        Raises:
            FlightctlException: If the response status is not 200 or 404.
        """
        if options.name:
            response = self.get(options)
            if not response:
                return ListResult(data=[])
            if options.deployments:
                deployments = cast(ListProtocol, response)
                return ListResult(data=deployments.items, metadata=deployments.metadata)
            return ListResult(data=[response])
        else:
            response = self.list(options)
            return ListResult(
                data=response.items,
                metadata=response.metadata,
                summary=getattr(response, "summary", None),
            )

    def create(
        self,
        resource: ResourceType,
        definition: Dict[str, Any],
        parent_name: Optional[str] = None,
    ) -> ResourceProtocol:
        """
        Creates a new resource in the API.

        Args:
            resource (ResourceType): The type of resource to create.
            definition (Dict[str, Any]): The resource definition.
            parent_name (Optional[str]): Parent resource name for nested resources.

        Returns:
            ResourceProtocol: The created resource.

        Raises:
            FlightctlException: If the creation fails.
        """
        api_type = API_MAPPING[resource]
        api_instance = api_type.api(self._get_client(resource))
        create_call = getattr(api_instance, api_type.create)
        api_exc = _resolve_for_version(
            api_type.api_version, "exceptions", "ApiException"
        )

        try:
            validate_resource_definition(resource, definition)
            request_obj = api_type.model.from_dict(definition)
            if resource in NESTED_RESOURCES and parent_name:
                return self.call_api(create_call, parent_name, request_obj)
            return self.call_api(create_call, request_obj)
        except api_exc as e:
            raise FlightctlApiException(f"Unable to create {resource.value}: {e}")

    def update(
        self,
        resource: ResourceType,
        existing_obj: ResourceProtocol,
        definition: Dict[str, Any],
        parent_name: Optional[str] = None,
    ) -> Tuple[bool, Dict[str, Any]]:
        """
        Updates an existing resource.

        The update is equivalent to a PATCH that merges the existing representation of the
        object with the new definition.  If no differences are found between the existing
        representation and new definition no request is made.

        Args:
            resource(ResourceType): The type of resource to update.
            existing (Dict[str, Any]): The current state of the resource.
            definition (Dict[str, Any]): The desired state of the resource.
            parent_name (Optional[str]): Parent resource name for nested resources.

        Returns:
            Tuple[bool, Dict[str, Any]]:
                - A boolean indicating whether the resource was updated (changed).
                - The updated resource as a dictionary if changes were made, otherwise the unchanged existing resource.

        Raises:
            FlightctlException: If the update fails or there are errors with the patch.
        """
        validate_resource_definition(resource, definition)
        changed: bool = False
        existing = existing_obj.to_dict()
        name = existing["metadata"]["name"]

        patch = get_patch(existing, definition)
        if resource is ResourceType.ENROLLMENT_APPROVAL_POLICY:
            # The policy API treats this as a precondition, never as a writable field.
            patch = [op for op in patch if op["path"] != "/metadata/resourceVersion"]
        obj, error = json_patch(existing, patch)
        if error:
            raise FlightctlException(f"There was an error with json_patch: {error}")

        match, diffs = diff_dicts(existing, obj)
        if diffs:
            api_type = API_MAPPING[resource]
            api_instance = api_type.api(self._get_client(resource))
            patch_call = getattr(api_instance, api_type.patch)
            if resource is ResourceType.ENROLLMENT_APPROVAL_POLICY:
                version = definition["metadata"].get("resourceVersion", existing["metadata"]["resourceVersion"])
                patch.insert(0, {"op": "test", "path": "/metadata/resourceVersion", "value": version})
                patch_cls = _resolve_for_version(
                    api_type.api_version, "models.enrollment_approval_policy_patch_request_inner",
                    "EnrollmentApprovalPolicyPatchRequestInner",
                )
            else:
                patch_cls = _resolve_for_version(
                    api_type.api_version, "models.patch_request_inner", "PatchRequestInner"
                )
            api_exc = _resolve_for_version(
                api_type.api_version, "exceptions", "ApiException"
            )

            try:
                patch_params = [patch_cls.from_dict(p) for p in patch]
                if resource in NESTED_RESOURCES and parent_name:
                    response = self.call_api(
                        patch_call, parent_name, name, patch_params
                    )
                else:
                    response = self.call_api(patch_call, name, patch_params)
                changed |= True
            except api_exc as e:
                raise FlightctlApiException(f"Unable to update {resource.value}: {e}")

        return changed, (response if diffs else existing_obj)

    def replace(
        self,
        resource: ResourceType,
        definition: Dict[str, Any],
        parent_name: Optional[str] = None,
    ) -> ResourceProtocol:
        """
        Replaces an existing resource.

        The replacement is equivalent to a PUT.

        Args:
            resource(ResourceType): The type of resource to replace.
            definition(Dict[str, Any]): The desired state of the resource.
            parent_name (Optional[str]): Parent resource name for nested resources.

        Returns:
            Dict[str, Any]: The result of the replace operation.
        """
        name = definition["metadata"]["name"]
        api_type = API_MAPPING[resource]
        api_instance = api_type.api(self._get_client(resource))
        replace_call = getattr(api_instance, api_type.replace)
        api_exc = _resolve_for_version(
            api_type.api_version, "exceptions", "ApiException"
        )

        try:
            validate_resource_definition(resource, definition)
            request_obj = api_type.model.from_dict(definition)
            if resource in NESTED_RESOURCES and parent_name:
                return self.call_api(replace_call, parent_name, name, request_obj)
            return self.call_api(replace_call, name, request_obj)
        except api_exc as e:
            raise FlightctlApiException(f"Unable to replace {resource.value}: {e}")

    def delete(
        self, resource: ResourceType, name: str, parent_name: Optional[str] = None
    ) -> Optional[ResourceProtocol]:
        """
        Deletes resources from the API.

        Args:
            resource (ResourceType): The API resource type.
            name (str): The resource name.
            parent_name (Optional[str]): Parent resource name for nested resources.

        Returns:
            Optional[ResourceProtocol]: The response body of the delete operation.
        """
        if not name:
            raise FlightctlApiException(
                "A resource name must be provided for deletion."
            )

        api_type = API_MAPPING[resource]
        api_instance = api_type.api(self._get_client(resource))
        delete_call = getattr(api_instance, api_type.delete)
        api_exc = _resolve_for_version(
            api_type.api_version, "exceptions", "ApiException"
        )
        try:
            if resource in NESTED_RESOURCES and parent_name:
                response = self.call_api(delete_call, parent_name, name)
            else:
                response = self.call_api(delete_call, name)
        except api_exc as e:
            raise FlightctlApiException(
                f"Unable to delete {resource.value} - {name}: {e}"
            )

        return response

    def approve(self, input: ApprovalOptions) -> None:
        """
        Makes an approval request via the API.

        Args:
            input (ApprovalOptions): Input containing the necessary approval data

        Raises:
            FlightctlException: If the approval request fails.
        """
        if input.resource is ResourceType.ENROLLMENT:
            # Enrollment requests require an additional body argument
            # TODO clean up the dict params -> input -> dict -> request serialization steps
            api_instance = EnrollmentrequestApi(self.client)
            body = EnrollmentRequestApproval.from_dict(input.to_request_params())
            try:
                self.call_api(api_instance.approve_enrollment_request, input.name, body)
            except ApiException as e:
                raise FlightctlApiException(
                    f"Unable to approve {input.resource.value} - {input.name}: {e}"
                )
        else:
            api_instance = CertificatesigningrequestApi(self.client)
            try:
                csr = self.call_api(
                    api_instance.get_certificate_signing_request, input.name
                )

                if csr.status is None:
                    csr.status = CertificateSigningRequestStatus(conditions=[])

                expected_type = (
                    ConditionType.CertificateSigningRequestApproved
                    if input.approved
                    else ConditionType.CertificateSigningRequestDenied
                )

                # Idempotency of certificate approval/denial is no longer handled in Flight Control.
                # This logic will be enforced within the Ansible collection instead.

                approved_denied_types = {
                    ConditionType.CertificateSigningRequestApproved,
                    ConditionType.CertificateSigningRequestDenied,
                }
                existing_conditions = [
                    c for c in csr.status.conditions if c.type in approved_denied_types
                ]
                if existing_conditions:
                    # If all existing AD conditions match the expected type it's an Idempotent case.
                    unique_types = {c.type for c in existing_conditions}
                    if unique_types == {expected_type}:
                        return

                    # Otherwise, remove all AD conditions to allow a clean state change.
                    csr.status.conditions = [
                        c
                        for c in csr.status.conditions
                        if c.type not in approved_denied_types
                    ]

                approval_type = Condition(
                    type=expected_type,
                    status=ConditionStatus.ConditionStatusTrue,
                    observed_generation=1,
                    last_transition_time=datetime.now().isoformat() + "Z",
                    message=(
                        "The request has been approved."
                        if input.approved
                        else "The request has been denied."
                    ),
                    reason="ManualApproval" if input.approved else "ManualDenial",
                )

                csr.status.conditions.append(approval_type)

                self.call_api(
                    api_instance.update_certificate_signing_request_approval,
                    input.name,
                    csr,
                )
            except ApiException as e:
                raise FlightctlApiException(
                    f"Unable to approve {input.resource.value} - {input.name}: {e}"
                )

    def decommission(
        self, device_name: str, definition: Dict[str, Any]
    ) -> ResourceProtocol:
        """
        Sends a decommission request for a device.

        Args:
            device_name (str): The name of the device to decommission.

        Returns:
            ResourceProtocol: The updated device resource after decommissioning.

        Raises:
            FlightctlApiException: If the request fails.
        """
        api_type = API_MAPPING[ResourceType.DEVICE]
        api_instance = api_type.api(self.client)

        if not hasattr(api_instance, "decommission_device"):
            raise FlightctlException(
                f"Decommissioning is not supported for resource type {ResourceType.DEVICE}"
            )

        decommission_call = api_instance.decommission_device

        target = definition.get("target", "Unenroll")

        try:
            target_enum = DeviceDecommissionTargetType(target)
        except ValueError:
            raise FlightctlException(
                f"Invalid target value: {target}. Must be 'Unenroll' or 'FactoryReset'"
            )

        try:
            device_decommission = DeviceDecommission(target=target_enum)
            return self.call_api(decommission_call, device_name, device_decommission)
        except ApiException as e:
            raise FlightctlApiException(
                f"Unable to decommission device {device_name}: {e}"
            )
