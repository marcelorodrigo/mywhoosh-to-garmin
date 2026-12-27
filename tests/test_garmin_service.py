import pytest
from services import garmin_service
from services.garmin_service import GarminService

def test_garmin_service_init():
    svc = GarminService(username='user', password='pass')
    assert svc.username == 'user'
    assert svc.password == 'pass'

def test_authenticate_prompts_for_mfa(monkeypatch):
    prompts = []

    class FakeGarmin:
        def __init__(self, username, password, prompt_mfa=None):
            self.prompt_mfa = prompt_mfa

        def login(self):
            if not self.prompt_mfa:
                raise garmin_service.GarminConnectConnectionError(
                    'Login failed: OAuth1 token is required for OAuth2 refresh'
                )
            if self.prompt_mfa() != '123456':
                raise AssertionError('wrong MFA code')

    monkeypatch.setattr(garmin_service, 'Garmin', FakeGarmin)
    monkeypatch.setattr(
        'builtins.input',
        lambda prompt='': prompts.append(prompt) or '123456'
    )

    svc = GarminService(username='user', password='pass')
    svc.authenticate()

    assert svc.is_authenticated()
    assert prompts and 'mfa' in prompts[0].lower()
