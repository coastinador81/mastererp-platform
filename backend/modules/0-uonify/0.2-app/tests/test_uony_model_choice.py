"""Cambiar la IA de Uony desde el chat (decisión del dueño, 11-12-2026)."""
from fastapi import HTTPException

from app import uony_model_choice_tool as tool

CATALOG = {'models': [
    {'id': 'gemini-3.5-flash', 'label': 'Calidad media', 'detail': '', 'efforts': ['medium']},
    {'id': 'gemini-3.1-pro-preview', 'label': 'Calidad alta', 'detail': '', 'efforts': ['medium']},
    {'id': 'gemini-4-carbon', 'label': 'Gemini 4 Carbon', 'detail': '', 'efforts': ['medium'], 'group': 'advanced'}],
    'preferences': {'model': 'auto', 'effort': 'medium'}}


class _Conn:
    def __init__(self, log):
        self.log = log

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params=()):
        self.log.append(params)


def _tools(monkeypatch):
    log = []
    monkeypatch.setattr(tool, 'options', lambda c, user: CATALOG)

    def resolve(model, effort, catalog):
        if model != 'auto' and model not in {m['id'] for m in catalog['models']}:
            raise HTTPException(409)
        return model, ''
    monkeypatch.setattr(tool, 'resolve', resolve)
    database = type('D', (), {'connect': lambda self: _Conn(log)})()
    return tool.ModelChoiceTools(database, {'id': 'u1'}), log


def test_quality_word_saves_its_slot(monkeypatch):
    tools, log = _tools(monkeypatch)
    result = tools.call({'choice': 'alta'})
    assert result['saved'] and result['model'] == 'gemini-3.1-pro-preview'
    assert log == [('u1', 'gemini-3.1-pro-preview', 'medium')]


def test_advanced_model_and_auto(monkeypatch):
    tools, log = _tools(monkeypatch)
    assert tools.call({'choice': 'gemini-4-carbon'})['name'] == 'Gemini 4 Carbon'
    assert tools.call({'choice': 'Auto'})['model'] == 'auto'


def test_unknown_model_is_refused_without_saving(monkeypatch):
    tools, log = _tools(monkeypatch)
    result = tools.call({'choice': 'gpt-9'})
    assert result['error'] == 'not_available' and not log


def test_no_choice_lists_options(monkeypatch):
    tools, log = _tools(monkeypatch)
    result = tools.call({})
    assert [o['id'] for o in result['options']][:2] == ['auto', 'gemini-3.5-flash'] and not log


def test_rejects_extra_arguments(monkeypatch):
    tools, _ = _tools(monkeypatch)
    assert tools.call({'choice': 'alta', 'x': 1})['error'] == 'invalid_tool'
