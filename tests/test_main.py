from main import load_config


def test_load_config_reads_mywhoosh_device_id(monkeypatch):
    for key, value in {
        'MYWHOOSH_EMAIL': 'test@example.com',
        'MYWHOOSH_PASSWORD': 'secret',
        'GARMIN_USERNAME': 'garmin',
        'GARMIN_PASSWORD': 'secret',
        'MYWHOOSH_DEVICE_ID': '11111111-1111-1111-1111-111111111111',
    }.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr('main.load_dotenv', lambda: None)

    assert load_config()['mywhoosh_device_id'] == '11111111-1111-1111-1111-111111111111'


def test_load_config_parses_mywhoosh_force_login(monkeypatch):
    for key, value in {
        'MYWHOOSH_EMAIL': 'test@example.com',
        'MYWHOOSH_PASSWORD': 'secret',
        'GARMIN_USERNAME': 'garmin',
        'GARMIN_PASSWORD': 'secret',
        'MYWHOOSH_FORCE_LOGIN': 'true',
    }.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr('main.load_dotenv', lambda: None)

    assert load_config()['mywhoosh_force_login'] is True


def test_load_config_force_login_defaults_false(monkeypatch):
    for key, value in {
        'MYWHOOSH_EMAIL': 'test@example.com',
        'MYWHOOSH_PASSWORD': 'secret',
        'GARMIN_USERNAME': 'garmin',
        'GARMIN_PASSWORD': 'secret',
    }.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv('MYWHOOSH_FORCE_LOGIN', raising=False)
    monkeypatch.setattr('main.load_dotenv', lambda: None)

    assert load_config()['mywhoosh_force_login'] is False
