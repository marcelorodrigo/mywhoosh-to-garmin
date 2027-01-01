import pytest

from main import load_config


def _set_env(monkeypatch, **overrides):
    for key in ('MYWHOOSH_DEVICE_ID', 'MYWHOOSH_FORCE_LOGIN'):
        monkeypatch.delenv(key, raising=False)
    env = {
        'MYWHOOSH_EMAIL': 'test@example.com',
        'MYWHOOSH_PASSWORD': 'secret',
        'GARMIN_USERNAME': 'garmin',
        'GARMIN_PASSWORD': 'secret',
        **overrides,
    }
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr('main.load_dotenv', lambda: None)


def test_load_config_reads_mywhoosh_device_id(monkeypatch):
    _set_env(monkeypatch, MYWHOOSH_DEVICE_ID='11111111-1111-1111-1111-111111111111')

    assert load_config()['mywhoosh_device_id'] == '11111111-1111-1111-1111-111111111111'


@pytest.mark.parametrize('value', ['true', 'TRUE', '1', 'yes', 'on'])
def test_load_config_parses_mywhoosh_force_login_truthy(monkeypatch, value):
    _set_env(monkeypatch, MYWHOOSH_FORCE_LOGIN=value)

    assert load_config()['mywhoosh_force_login'] is True


@pytest.mark.parametrize('value', [None, '', 'false', '0', 'off'])
def test_load_config_parses_mywhoosh_force_login_falsy(monkeypatch, value):
    if value is None:
        _set_env(monkeypatch)
    else:
        _set_env(monkeypatch, MYWHOOSH_FORCE_LOGIN=value)

    assert load_config()['mywhoosh_force_login'] is False
