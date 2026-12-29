import pytest

from plugins.module_utils.constants import API_MAPPING, ResourceType


def test_enrollment_approval_policy_is_mapped_as_a_v1beta1_resource():
    EnrollmentapprovalpolicyApi = pytest.importorskip(
        "flightctl.api.enrollmentapprovalpolicy_api"
    ).EnrollmentapprovalpolicyApi
    from flightctl.models.enrollment_approval_policy import EnrollmentApprovalPolicy

    mapping = API_MAPPING[ResourceType.ENROLLMENT_APPROVAL_POLICY]

    assert mapping.api is EnrollmentapprovalpolicyApi
    assert mapping.model is EnrollmentApprovalPolicy
    assert mapping.api_version == "v1beta1"
    assert mapping.get == "get_enrollment_approval_policy"
    assert mapping.create == "create_enrollment_approval_policy"
    assert mapping.list == "list_enrollment_approval_policies"
    assert mapping.patch == "patch_enrollment_approval_policy"
    assert mapping.replace == "replace_enrollment_approval_policy"
    assert mapping.delete == "delete_enrollment_approval_policy"


def test_enrollment_approval_policy_model_preserves_v1_5_fields():
    EnrollmentApprovalPolicy = pytest.importorskip(
        "flightctl.models.enrollment_approval_policy"
    ).EnrollmentApprovalPolicy
    policy = EnrollmentApprovalPolicy.from_dict(
        {
            "apiVersion": "flightctl.io/v1beta1",
            "kind": "EnrollmentApprovalPolicy",
            "metadata": {"name": "default-policy"},
            "spec": {
                "certificateName": "enrollment-cert",
                "matchExpression": 'systemInfo.architecture == "amd64"',
                "deviceLabels": {"managed": "true"},
                "allowedIncomingLabels": ["site"],
                "approvalLimit": 10,
                "autoApprovalWindowDays": 30,
            },
        }
    )

    assert policy.spec.allowed_incoming_labels == ["site"]
    assert policy.spec.approval_limit == 10
    assert policy.spec.auto_approval_window_days == 30
    assert policy.to_dict()["spec"]["approvalLimit"] == 10
