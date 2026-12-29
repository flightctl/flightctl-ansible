import json
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import pytest
from flightctl.models.enrollment_request_approval import EnrollmentRequestApproval
from flightctl.rest import RESTClientObject, RESTResponse
from urllib3.response import HTTPResponse

from plugins.modules import (
    flightctl_certificate_management,
    flightctl_device_logs_info,
    flightctl_resource,
    flightctl_resource_info,
)
from tests.unit.utils import set_module_args

HAS_DECISION_FIELDS = "resource_version" in EnrollmentRequestApproval.model_fields
API_VERSION = "flightctl.io/v1beta1"


def resource(kind, spec):
    return {
        "apiVersion": API_VERSION,
        "kind": kind,
        "metadata": {"name": "edge-01"},
        "spec": spec,
    }


def response(body, status=200):
    if isinstance(body, bytes):
        content_type = "application/x-ndjson"
    else:
        content_type = "application/json"
        body = json.dumps(body).encode()
    return RESTResponse(
        HTTPResponse(body=body, status=status, headers={"Content-Type": content_type})
    )


def run_module(module, params, replies, capsys, *, success=True):
    set_module_args(
        {
            "flightctl_host": "https://example.test",
            "flightctl_token": "test-token",
            **params,
        }
    )
    with (
        patch.object(RESTClientObject, "request", side_effect=replies) as transport,
        pytest.raises(SystemExit) as exit_status,
    ):
        module.main()
    result = json.loads(capsys.readouterr().out)
    assert exit_status.value.code == (0 if success else 1), result
    return result, transport.call_args_list


@pytest.mark.parametrize(
    ("kind", "spec", "field"),
    [
        (
            "Repository",
            {"type": "oci", "registry": "registry.example", "devicePullAccess": True},
            "devicePullAccess",
        ),
        (
            "Device",
            {
                "updatePolicy": {
                    "updateSchedule": {
                        "oneTimeWindows": [
                            {
                                "date": "2027-01-15",
                                "startTime": "22:00",
                                "startGraceDuration": "30m",
                            }
                        ]
                    }
                }
            },
            "oneTimeWindows",
        ),
        (
            "Fleet",
            {
                "template": {
                    "spec": {
                        "updatePolicy": {
                            "downloadSchedule": {
                                "at": "0 2 * * *",
                                "startGraceDuration": "15m",
                                "oneTimeWindows": [
                                    {
                                        "date": "2027-01-15",
                                        "startTime": "22:00",
                                        "startGraceDuration": "30m",
                                        "timeZone": "Europe/Paris",
                                    }
                                ],
                            }
                        }
                    }
                }
            },
            "oneTimeWindows",
        ),
    ],
)
def test_resource_definition_reaches_create_without_losing_fields(
    kind, spec, field, capsys
):
    definition = resource(kind, spec)
    result, calls = run_module(
        flightctl_resource,
        {"resource_definition": definition},
        [response({}, 404), response(definition, 201)],
        capsys,
        success=HAS_DECISION_FIELDS,
    )
    if HAS_DECISION_FIELDS:
        assert calls[1].args[0] == "POST"
        body_spec = calls[1].kwargs["body"]["spec"]
        for key, value in spec.items():
            assert body_spec[key] == value
        assert result["changed"] is True
    else:
        assert len(calls) == 1
        assert field in result["msg"] and "1.5" in result["msg"]


@pytest.mark.parametrize("kind", ["Device", "Fleet"])
@pytest.mark.parametrize(
    ("spec", "error"),
    [
        ({"firmware": {}}, "spec.firmware"),
        ({"configResources": [{"type": "http"}]}, "configResources is rendered"),
    ],
)
@pytest.mark.parametrize(
    ("exists", "options"),
    [
        (False, {}),
        (True, {}),
        (True, {"force_update": True}),
        (False, {"_ansible_check_mode": True}),
        (True, {"_ansible_check_mode": True}),
    ],
    ids=["create", "patch", "replace", "check-create", "check-update"],
)
def test_resource_rejects_unsupported_device_fields(
    kind, spec, error, exists, options, capsys
):
    desired = {"template": {"spec": spec}} if kind == "Fleet" else spec
    existing = resource(kind, {"template": {"spec": {}}} if kind == "Fleet" else {})
    result, calls = run_module(
        flightctl_resource,
        {"resource_definition": resource(kind, desired), **options},
        [response(existing) if exists else response({}, 404)],
        capsys,
        success=False,
    )
    assert error in result["msg"]
    expected_methods = [] if options.get("_ansible_check_mode") else ["GET"]
    assert [call.args[0] for call in calls] == expected_methods


def test_check_mode_validates_every_device_in_list(capsys):
    devices = {
        "kind": "DeviceList",
        "items": [resource("Device", {}), resource("Device", {"firmware": {}})],
    }
    result, calls = run_module(
        flightctl_resource,
        {"resource_definition": devices, "_ansible_check_mode": True},
        [],
        capsys,
        success=False,
    )
    assert "spec.firmware" in result["msg"]
    assert not calls


def test_device_http_config_provider_reaches_create(capsys):
    provider = {
        "name": "settings",
        "httpRef": {"repository": "settings", "filePath": "/etc/app.conf"},
    }
    device = resource("Device", {"config": [provider]})
    result, calls = run_module(
        flightctl_resource,
        {"resource_definition": device},
        [response({}, 404), response(device, 201)],
        capsys,
    )
    assert result["changed"]
    assert calls[1].kwargs["body"]["spec"]["config"] == [provider]


@pytest.mark.skipif(
    not HAS_DECISION_FIELDS, reason="Requires the 1.5 rendered Device response"
)
def test_rendered_device_info_preserves_scoped_registry_access(capsys):
    registry = {
        "type": "registry",
        "name": "registry:registry.example",
        "registry": "registry.example",
        "scheme": "https",
        "skipServerVerification": False,
        "access": [{"scope": "edge", "consumers": [{"type": "os"}]}],
    }
    device = resource("Device", {"configResources": [registry]})
    result, calls = run_module(
        flightctl_resource_info,
        {"kind": "Device", "name": "edge-01", "rendered": True},
        [response(device)],
        capsys,
    )
    assert urlsplit(calls[0].args[1]).path.endswith("/devices/edge-01/rendered")
    assert result["result"]["data"][0]["spec"]["configResources"] == [registry]


@pytest.mark.parametrize(
    ("kind", "selector"),
    [
        ("Device", "status.updateStage in (Staged,Applying)"),
        ("CertificateSigningRequest", "enrollmentCredential=true"),
    ],
)
def test_info_sends_field_selectors(kind, selector, capsys):
    result, calls = run_module(
        flightctl_resource_info,
        {"kind": kind, "field_selector": selector},
        [
            response(
                {
                    "apiVersion": API_VERSION,
                    "kind": kind + "List",
                    "metadata": {},
                    "items": [],
                }
            )
        ],
        capsys,
    )
    assert parse_qs(urlsplit(calls[0].args[1]).query)["fieldSelector"] == [selector]
    assert result["result"]["data"] == []


def test_manual_rejection_uses_expected_version_and_reason(capsys):
    pending = resource("EnrollmentRequest", {"csr": "test"})
    decision = {
        "approved": False,
        "approvedAt": "2026-12-20T08:00:00Z",
        "approvedBy": "admin",
    }
    params = {
        "kind": "EnrollmentRequest",
        "name": "edge-01",
        "approved": False,
        "reason": "Serial number mismatch",
        "resource_version": "7",
    }
    result, calls = run_module(
        flightctl_certificate_management,
        params,
        [response(pending), response(decision)],
        capsys,
        success=HAS_DECISION_FIELDS,
    )
    if HAS_DECISION_FIELDS:
        assert result["changed"]
        assert calls[1].kwargs["body"] == {
            "approved": False,
            "reason": params["reason"],
            "resourceVersion": "7",
            "replaceLabels": False,
        }
    else:
        assert not calls
        assert "require flightctl-client 1.5" in result["msg"]


@pytest.mark.skipif(
    not HAS_DECISION_FIELDS, reason="Requires the 1.5 enrollment status schema"
)
def test_resource_returns_server_owned_enrollment_policy_fields(capsys):
    definition = resource("EnrollmentRequest", {"csr": "test"})
    status = {
        "conditions": [],
        "enrollmentPolicyName": "lab",
        "enrollmentPolicyResourceVersion": "4",
        "enrollmentCertificateName": "enrollment-cert",
    }
    result, calls = run_module(
        flightctl_resource,
        {"resource_definition": definition},
        [response({}, 404), response({**definition, "status": status}, 201)],
        capsys,
    )
    assert calls[-1].args[0] == "POST"
    assert result["result"]["status"] == status


@pytest.mark.skipif(not HAS_DECISION_FIELDS, reason="Requires EnrollmentApprovalPolicy")
@pytest.mark.parametrize("expected_version", [None, "4"])
@pytest.mark.parametrize("replace", [False, True])
def test_policy_updates_preserve_the_reviewed_version(
    expected_version, replace, capsys
):
    policy = resource(
        "EnrollmentApprovalPolicy",
        {
            "certificateName": "enrollment-cert",
            "matchExpression": "false",
            "deviceLabels": {},
        },
    )
    policy["metadata"].update(resourceVersion="7", labels={"site.example/zone": "west"})
    definition = {
        **policy,
        "metadata": {"name": "edge-01", "labels": {"site.example/zone": "east"}},
    }
    if expected_version:
        definition["metadata"]["resourceVersion"] = expected_version
    result, calls = run_module(
        flightctl_resource,
        {"resource_definition": definition, "force_update": replace},
        [response(policy), response(policy)],
        capsys,
    )
    assert result["changed"]
    body = calls[1].kwargs["body"]
    if replace:
        assert calls[1].args[0] == "PUT"
        assert body["metadata"]["resourceVersion"] == (expected_version or "7")
    else:
        assert calls[1].args[0] == "PATCH"
        assert body == [
            {
                "op": "test",
                "path": "/metadata/resourceVersion",
                "value": expected_version or "7",
            },
            {
                "op": "replace",
                "path": "/metadata/labels/site.example~1zone",
                "value": "east",
            },
        ]


@pytest.mark.skipif(
    not HAS_DECISION_FIELDS, reason="Requires the 1.5 rendered Device response"
)
def test_rendered_device_info_preserves_log_sessions_on_accepted_response(capsys):
    session = {"sessionID": "test-session", "expiresAt": "2027-01-15T22:00:00Z"}
    device = resource("Device", {"logSessions": [session]})
    result, calls = run_module(
        flightctl_resource_info,
        {"kind": "Device", "name": "edge-01", "rendered": True},
        [response(device, 202)],
        capsys,
    )
    assert urlsplit(calls[0].args[1]).path.endswith("/devices/edge-01/rendered")
    assert (
        result["result"]["data"][0]["spec"]["logSessions"][0]["sessionID"]
        == "test-session"
    )


@pytest.mark.skipif(
    not HAS_DECISION_FIELDS, reason="Requires an enrollment rejection snapshot"
)
@pytest.mark.parametrize(
    ("approved", "version", "approved_again"),
    [
        (False, None, False),
        (True, None, False),
        (True, "8", False),
        (True, None, True),
    ],
)
def test_rejected_enrollment_requires_explicit_version_for_override(
    approved, version, approved_again, capsys
):
    existing = resource("EnrollmentRequest", {"csr": "test"})
    at = "2026-12-20T08:00:00Z"
    existing["status"] = {
        "conditions": [
            {
                "type": "Approved",
                "status": "True" if approved_again else "False",
                "lastTransitionTime": at,
                "reason": "Decision",
                "message": "Reviewed",
            }
        ],
        "rejection": {
            "rejectedAt": at,
            "rejectedBy": "admin",
            "reason": "Review needed",
        },
    }
    params = {
        "kind": "EnrollmentRequest",
        "name": "edge-01",
        "approved": approved,
        "resource_version": version,
    }
    decision = {"approved": True, "approvedAt": at, "approvedBy": "admin"}
    missing_version = approved and not approved_again and version is None
    result, calls = run_module(
        flightctl_certificate_management,
        params,
        [response(existing), response(decision)],
        capsys,
        success=not missing_version,
    )
    if version:
        assert (
            result["changed"] and calls[1].kwargs["body"]["resourceVersion"] == version
        )
    elif missing_version:
        assert len(calls) == 1 and "resource_version is required" in result["msg"]
    else:
        assert len(calls) == 1 and not result["changed"]


@pytest.mark.parametrize("terminal", [False, True])
def test_device_log_snapshot_handles_terminal_status_and_explicit_follow_false(
    terminal, capsys
):
    content = {"content": "one\u2028two\n"}
    records = [content]
    if terminal:
        records.append({"status": {"code": 502, "message": "Agent disconnected"}})
    raw = "\n".join(json.dumps(r, ensure_ascii=False) for r in records).encode()
    params = {
        "source": "file",
        "path": "/var/log/messages",
        "name": "edge-01",
        "follow": False,
        "line_offset": 0,
    }
    result, calls = run_module(
        flightctl_device_logs_info,
        params,
        [response(raw)],
        capsys,
        success=HAS_DECISION_FIELDS and not terminal,
    )
    if HAS_DECISION_FIELDS:
        assert result["result"]["records"] == records
        query = parse_qs(urlsplit(calls[0].args[1]).query)
        assert query["lineOffset"] == ["0"]
        if terminal:
            assert "502" in result["msg"] and "Agent disconnected" in result["msg"]
    else:
        assert not calls and "require flightctl-client 1.5" in result["msg"]
