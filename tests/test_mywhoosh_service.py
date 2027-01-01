from unittest.mock import MagicMock, patch

import pytest

from services.mywhoosh_service import MyWhooshService


def _mock_response(payload):
    response = MagicMock()
    response.json.return_value = payload
    response.raise_for_status.return_value = None
    return response


def test_mywhoosh_service_init():
    svc = MyWhooshService(email='test@example.com', password='secret')
    assert svc.email == 'test@example.com'
    assert svc.password == 'secret'


def test_authenticate_sends_configured_device_id():
    svc = MyWhooshService(
        email='test@example.com',
        password='secret',
        device_id='11111111-1111-1111-1111-111111111111',
    )
    response = _mock_response({'Success': True, 'AccessToken': 't', 'WhooshId': 'w'})
    with patch('services.mywhoosh_service.requests.post', return_value=response) as post:
        svc.authenticate()
    assert post.call_args.kwargs['json']['DeviceId'] == '11111111-1111-1111-1111-111111111111'


def test_authenticate_reports_active_session_on_other_device():
    svc = MyWhooshService(email='test@example.com', password='secret')
    response = _mock_response({
        'Success': False,
        'Message': 'You are already logged in from another device.',
        'LoginType': 4,
    })
    with patch('services.mywhoosh_service.requests.post', return_value=response):
        with pytest.raises(RuntimeError) as exc:
            svc.authenticate()
    message = str(exc.value)
    assert 'LoginType 4' in message
    assert 'log out' in message.lower()


def test_authenticate_not_forced_on_login_type_4():
    svc = MyWhooshService(email='test@example.com', password='secret')
    response = _mock_response({
        'Success': False,
        'Message': 'You are already logged in from another device.',
        'LoginType': 4,
    })
    with patch('services.mywhoosh_service.requests.post', return_value=response) as post:
        with pytest.raises(RuntimeError):
            svc.authenticate()
    assert post.call_count == 1
    assert post.call_args.kwargs['json']['Action'] == 1001


def test_authenticate_force_login_retries_with_action_7001():
    svc = MyWhooshService(
        email='test@example.com',
        password='secret',
        device_id='11111111-1111-1111-1111-111111111111',
        force_login=True,
    )
    busy = _mock_response({
        'Success': False,
        'Message': 'You are already logged in from another device.',
        'LoginType': 4,
    })
    ok = _mock_response({
        'Success': True,
        'LoginType': 1,
        'AccessToken': 'new-token',
        'RefreshToken': 'new-refresh',
        'WhooshId': 'w',
    })
    with patch('services.mywhoosh_service.requests.post', side_effect=[busy, ok]) as post:
        svc.authenticate()
    assert post.call_count == 2
    first, second = post.call_args_list
    assert first.kwargs['json']['Action'] == 1001
    assert second.kwargs['json']['Action'] == 7001
    assert second.kwargs['json']['DeviceId'] == '11111111-1111-1111-1111-111111111111'
    assert second.kwargs['json']['Username'] == 'test@example.com'
    assert svc.access_token == 'new-token'
    assert svc.refresh_token == 'new-refresh'
    assert svc.whoosh_id == 'w'


def test_authenticate_force_login_success_on_first_try_skips_7001():
    svc = MyWhooshService(email='test@example.com', password='secret', force_login=True)
    ok = _mock_response({'Success': True, 'AccessToken': 't', 'WhooshId': 'w'})
    with patch('services.mywhoosh_service.requests.post', return_value=ok) as post:
        svc.authenticate()
    assert post.call_count == 1
    assert post.call_args.kwargs['json']['Action'] == 1001


def test_authenticate_force_login_failure_raises_with_details():
    svc = MyWhooshService(email='test@example.com', password='secret', force_login=True)
    busy = _mock_response({
        'Success': False,
        'Message': 'You are already logged in from another device.',
        'LoginType': 4,
    })
    with patch('services.mywhoosh_service.requests.post', return_value=busy) as post:
        with pytest.raises(RuntimeError) as exc:
            svc.authenticate()
    assert post.call_count == 2
    assert 'LoginType 4' in str(exc.value)


def test_authenticate_reports_device_trust_verification():
    svc = MyWhooshService(email='test@example.com', password='secret')
    response = _mock_response({
        'Success': False,
        'Message': 'Device trust verification required.',
    })
    with patch('services.mywhoosh_service.requests.post', return_value=response):
        with pytest.raises(RuntimeError) as exc:
            svc.authenticate()
    assert 'MYWHOOSH_DEVICE_ID' in str(exc.value)
