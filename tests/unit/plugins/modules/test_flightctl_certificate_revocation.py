from unittest.mock import MagicMock, patch

import pytest

from plugins.modules.flightctl_certificate_revocation import (
    EnrollmentCertificateRevocationRequest,
)

MODULE_PATH = "plugins.modules.flightctl_certificate_revocation"
API_CLASS = f"{MODULE_PATH}.CertificatesigningrequestApi"
MODULE_CLASS = f"{MODULE_PATH}.FlightctlAPIModule"


def _mock_module(check_mode=False):
    module = MagicMock()
    module.params = {"name": "enrollment-csr", "reason": "credential compromised"}
    module.check_mode = check_mode
    module.client = MagicMock()
    module.exit_json.side_effect = SystemExit(0)
    return module


def test_certificate_revocation_calls_api_with_reason():
    if EnrollmentCertificateRevocationRequest is None:
        pytest.skip("Requires the 1.5 certificate revocation API")
    module = _mock_module()
    api = MagicMock()
    result = {"metadata": {"name": "enrollment-csr"}}
    module.call_api.return_value = result

    with patch(MODULE_CLASS, return_value=module), patch(API_CLASS, return_value=api):
        from plugins.modules.flightctl_certificate_revocation import main

        with pytest.raises(SystemExit):
            main()

    request = module.call_api.call_args.args[2]
    assert isinstance(request, EnrollmentCertificateRevocationRequest)
    assert request.to_dict() == {"reason": "credential compromised"}
    module.call_api.assert_called_once_with(
        api.revoke_certificate_signing_request,
        "enrollment-csr",
        request,
    )
    module.exit_json.assert_called_once_with(changed=True, result=result)


def test_certificate_revocation_check_mode_does_not_call_api():
    module = _mock_module(check_mode=True)
    module.fail_json.side_effect = SystemExit(1)

    with patch(MODULE_CLASS, return_value=module), patch(API_CLASS) as api_class:
        from plugins.modules.flightctl_certificate_revocation import main

        with pytest.raises(SystemExit):
            main()

    api_class.assert_not_called()
    module.call_api.assert_not_called()
    if EnrollmentCertificateRevocationRequest is None:
        module.fail_json.assert_called_once_with(
            msg="Certificate revocation requires flightctl-client 1.5 or later"
        )
    else:
        module.exit_json.assert_called_once_with(changed=True)
