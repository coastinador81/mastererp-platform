"""Ronda 5 de Carbon (ai-dev, 11-12-2026): la ficha no muestra sugerencias entre corchetes."""
from app.uony_listing_text import clean_listing


def test_removes_bracketed_suggestions_from_title_and_bullets():
    text = ('Título: Make It Possible by Uonify Kit de Construcción [¿con X piezas de madera?] para Niños\n'
            '1. Aprende jugando [¿incluye guía de montaje?].\n'
            '2. Piezas resistentes [¿material plástico ABS?]\n'
            '3. Muchas figuras [¿cuántas piezas trae, 120 piezas?]\n\n'
            '¿Cuántas piezas trae?')
    assert clean_listing(text) == ('Título: Make It Possible by Uonify Kit de Construcción para Niños\n'
                                   '1. Aprende jugando.\n'
                                   '2. Piezas resistentes\n'
                                   '3. Muchas figuras\n\n'
                                   '¿Cuántas piezas trae?')


def test_keeps_links_and_plain_brackets():
    text = 'Mira [la guía](https://ejemplo.test) y el paso [2] del manual.'
    assert clean_listing(text) == text


def test_removes_confirm_notes():
    assert clean_listing('Kit educativo [dato por confirmar: edad].') == 'Kit educativo.'


def test_non_text_is_untouched():
    assert clean_listing(None) is None
