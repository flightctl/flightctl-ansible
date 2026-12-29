from unittest.mock import MagicMock, patch

import pytest

from plugins.modules.flightctl_device_enrollment_credential_override import (
    DeviceEnrollmentCredentialOverrideRequest,
)

MODULE_PATH = "plugins.modules.flightctl_device_enrollment_credential_override"
API_CLASS = f"{MODULE_PATH}.DeviceApi"
MODULE_CLASS = f"{MODULE_PATH}.FlightctlAPIModule"


def _mock_module(check_mode=False):
    module = MagicMock()
    module.params = {"name": "device-1", "reason": "credential rotation verified"}
    module.check_mode = check_mode
    module.client = MagicMock()
    module.exit_json.side_effect = SystemExit(0)
    return module


def test_device_enrollment_credential_override_calls_api_with_reason():
    if DeviceEnrollmentCredentialOverrideRequest is None:
        pytest.skip("Requires the 1.5 device enrollment credential override API")
    module = _mock_module()
    api = MagicMock()
    result = {"metadata": {"name": "device-1"}}
    module.call_api.return_value = result

    with patch(MODULE_CLASS, return_value=module), patch(API_CLASS, return_value=api):
        from plugins.modules.flightctl_device_enrollment_credential_override import (
            main,
        )

        with pytest.raises(SystemExit):
            main()

    request = module.call_api.call_args.args[2]
    assert isinstance(request, DeviceEnrollmentCredentialOverrideRequest)
    assert request.to_dict() == {"reason": "credential rotation verified"}
    module.call_api.assert_called_once_with(
        api.override_device_enrollment_credential,
        "device-1",
        request,
    )
    module.exit_json.assert_called_once_with(changed=True, result=result)


def test_device_enrollment_credential_override_check_mode_does_not_call_api():
    module = _mock_module(check_mode=True)
    module.fail_json.side_effect = SystemExit(1)

    with patch(MODULE_CLASS, return_value=module), patch(API_CLASS) as api_class:
        from plugins.modules.flightctl_device_enrollment_credential_override import (
            main,
        )

        with pytest.raises(SystemExit):
            main()

    api_class.assert_not_called()
    module.call_api.assert_not_called()
    if DeviceEnrollmentCredentialOverrideRequest is None:
        module.fail_json.assert_called_once_with(
            msg="Device enrollment credential override requires flightctl-client 1.5 or later"
        )
    else:
        module.exit_json.assert_called_once_with(changed=True)
