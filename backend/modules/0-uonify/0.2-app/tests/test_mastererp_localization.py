from contextlib import contextmanager
from unittest.mock import Mock
from app.mastererp_localization import public_localization


def database_with(rows):
    connection = Mock()
    connection.execute.return_value.fetchall.return_value = rows
    @contextmanager
    def connect():
        yield connection
    return Mock(connect=connect), connection


def test_legacy_locale_uses_only_the_choice_recorded_for_the_authorized_tenant():
    database, connection = database_with([{'locale': 'pt-PT'}])
    result = public_localization(database, {'tenant_id': 'authorized-space', 'default_locale': 'es'})
    assert result['localization']['baseLocale'] == 'pt-PT'
    assert connection.execute.call_args.args[1] == ('authorized-space',)


def test_explicit_tenant_language_wins_without_reading_the_old_intake():
    database = Mock()
    result = public_localization(database, {'tenant_id': 'space', 'default_locale': 'es-ES', 'preferred_locale': 'pt-PT'})
    assert result == {'localization': {'baseLocale': 'es-ES', 'preferredLocale': 'pt-PT'}}
    database.connect.assert_not_called()
    assert public_localization(database, None) == {}
    assert public_localization(database, {'tenant_id': 'space'}) == {}


def test_conflicting_intakes_do_not_guess_a_language_or_write_data():
    database, connection = database_with([{'locale': 'pt-PT'}, {'locale': 'es-ES'}])
    assert public_localization(database, {'tenant_id': 'space', 'default_locale': 'es'})['localization']['baseLocale'] == 'es'
    assert connection.execute.call_count == 1
    assert connection.execute.call_args.args[0].lstrip().startswith('SELECT')
