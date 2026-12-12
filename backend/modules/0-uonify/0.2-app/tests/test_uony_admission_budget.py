"""Límite diario de pruebas (11-12): por proyecto, o en cualquier chat con la marca."""
from types import SimpleNamespace

from app.uony_admission_budget import admission_budget

PILOT = '432cc36c-0000-4000-8000-000000000001'
PROJECT = '8598aae6-52ff-4495-b82a-20852090a548'


def _settings(**extra):
    base = dict(test_daily_request_limit=200, adk_pilot_user_ids=(PILOT,),
                test_project_ids=(PROJECT,), test_limit_any_project=False)
    return SimpleNamespace(**{**base, **extra})


def test_listed_project_rises_and_chat_without_project_does_not():
    assert admission_budget(_settings(), {'id': PILOT}, PROJECT) == 200
    assert admission_budget(_settings(), {'id': PILOT}, None) == 50


def test_any_project_flag_rises_every_chat_of_a_pilot_only():
    settings = _settings(test_limit_any_project=True)
    assert admission_budget(settings, {'id': PILOT}, None) == 200
    assert admission_budget(settings, {'id': PILOT}, 'no-uuid') == 200
    assert admission_budget(settings, {'id': 'otro'}, None) == 50


def test_out_of_range_limit_stays_at_50():
    assert admission_budget(_settings(test_daily_request_limit=500,
                                      test_limit_any_project=True), {'id': PILOT}, None) == 50
