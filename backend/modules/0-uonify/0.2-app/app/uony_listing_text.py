"""Texto de venta limpio (prueba en ai-dev, ronda 5 de Carbon, 11-12-2026).

El modelo a veces deja dentro de la ficha sugerencias entre corchetes como
«[¿material plástico ABS?]» o «[¿con X piezas de madera?]»: datos supuestos que
el cliente pegaría en Amazon. Se quitan del texto que se ve, en directo y al
guardar. Solo corchetes con una pregunta o un dato por confirmar; un enlace
Markdown «[texto](url)» y cualquier otro corchete se quedan como están.
"""
import re

_SUGGESTION = re.compile(r'[ \t]*\[(?=[^\]\n]*(?:[¿?]|\bconfirm))[^\]\n]{1,200}\](?!\()')
_SPACE_BEFORE_PUNCT = re.compile(r'[ \t]+([.,;:!?])')
_DOUBLE_SPACE = re.compile(r'(?<=\S)[ \t]{2,}')


def clean_listing(text):
    """El texto sin sugerencias entre corchetes; igual si no tiene ninguna."""
    if not isinstance(text, str) or '[' not in text:
        return text
    cleaned = _SUGGESTION.sub('', text)
    if cleaned == text:
        return text
    cleaned = _SPACE_BEFORE_PUNCT.sub(r'\1', cleaned)
    return _DOUBLE_SPACE.sub(' ', cleaned)
