"""Qué es cada modelo de Google, solo por su id (sin red): capacidad, versión y nombres.

Decisión del dueño (10-12-2026): el cliente nunca elige modelo, elige calidad (alta, media o
baja) y Uonify asigna el modelo de cada capacidad. Para eso hay que reconocer los ids nuevos sin
tocar el código, también los de nombre de elemento de Gemini 4 (gemini-4-carbon, -neon...).
"""
from __future__ import annotations

import re

# Capacidades que ve el cliente (con calidad) y las internas de Uony.
CAPABILITIES = ('chat', 'vivo', 'transcripcion', 'imagen', 'video', 'video_omni', 'voz_off',
                'musica')
QUALITIES = ('alta', 'media', 'baja')

_NUM = r'(\d+(?:\.\d+)?)'
_FAMILY_WORDS = frozenset({'flash', 'pro', 'live', 'image', 'tts', 'embedding', 'transcribe',
                           'omni', 'nano', 'exp', 'preview', 'lite', 'translate', 'native'})
_PATTERNS = (
    ('vivo', re.compile(rf'gemini-{_NUM}-live')),
    ('transcripcion', re.compile(rf'gemini-{_NUM}-transcribe-live')),
    ('voz_off', re.compile(rf'gemini-{_NUM}-(flash|flash-lite|pro)-tts')),
    ('imagen', re.compile(rf'gemini-nano-banana-{_NUM}')),
    ('imagen', re.compile(rf'gemini-{_NUM}-(flash|flash-lite|pro)-image')),
    ('video', re.compile(rf'veo-{_NUM}(-fast|-lite)?-generate-(\d{{3}})')),
    ('video_omni', re.compile(rf'gemini-omni-{_NUM}-flash(-preview)?')),
    ('musica', re.compile(rf'lyria-{_NUM}-(clip|pro)(-preview)?')),
    ('chat', re.compile(rf'gemini-{_NUM}-(flash|flash-lite|pro)(-preview)?')),
    # Gemini 4 y siguientes: nombre de elemento (gemini-4-carbon, gemini-4-neon...).
    ('chat', re.compile(r'gemini-(\d+)-([a-z]{3,12})')),
)
# Capacidades con calidad para el cliente y su modelo base (el que se usa si no hay estado).
QUALITY_BASES = {
    'chat': {'alta': 'gemini-3.1-pro-preview', 'media': 'gemini-3.5-flash',
             'baja': 'gemini-3.5-flash-lite'},
    'imagen': {'alta': 'gemini-3-pro-image', 'media': 'gemini-3.1-flash-image',
               'baja': 'gemini-nano-banana-2.1'},
    'video': {'alta': 'veo-3.1-generate-001', 'media': 'veo-3.1-fast-generate-001',
              'baja': 'veo-3.1-fast-generate-001'},
    'video_omni': {'alta': 'gemini-omni-1.1-flash-preview',
                   'media': 'gemini-omni-1.1-flash-preview',
                   'baja': 'gemini-omni-1.1-flash-preview'},
    'voz_off': {'alta': 'gemini-2.5-flash-tts', 'media': 'gemini-2.5-flash-tts',
                'baja': 'gemini-2.5-flash-tts'},
    'musica': {'alta': 'lyria-3-clip-preview', 'media': 'lyria-3-clip-preview',
               'baja': 'lyria-3-clip-preview'},
}
# Modelos fijos que no son de Vertex (no se versionan por id).
FIXED = {'chirp-3-hd': 'voz_off'}


def capability_of(model):
    """La capacidad de un id, o None si no es un modelo que Uonify sepa usar."""
    if not isinstance(model, str):
        return None
    if model in FIXED:
        return FIXED[model]
    for capability, pattern in _PATTERNS:
        match = pattern.fullmatch(model)
        if not match:
            continue
        if capability == 'chat' and pattern.pattern.endswith('([a-z]{3,12})'):
            if match.group(2) in _FAMILY_WORDS:
                return None
        return capability
    return None


def version(model):
    """Tupla comparable de la versión (mayor, menor), o () si no se reconoce."""
    if not isinstance(model, str):
        return ()
    match = re.search(r'-(\d+)(?:\.(\d+))?(?=-|$)', model)
    if not match:
        return ()
    return (int(match.group(1)), int(match.group(2) or 0))


def is_preview(model):
    return isinstance(model, str) and model.endswith('-preview')


# --------------------------------------------------------------------------- nombres

def display_to_ids(display: str):
    """Ids candidatos de un nombre y de lo que lleve entre paréntesis («Nano Banana 2 Lite
    (Gemini 3.1 Flash-Lite Image)»)."""
    parts = re.findall(r'\(([^)]*)\)', display or '')
    outer = re.sub(r'\([^)]*\)', ' ', display or '')
    found = []
    for part in (outer, *parts):
        found += _one_display(part)
    return list(dict.fromkeys(found))


def _one_display(display: str):
    """Ids candidatos para un nombre de las páginas de Google («Gemini 4 Carbon» ->
    gemini-4-carbon; «Veo 3.1 Fast» -> veo-3.1-fast-generate-001...). Se confirman luego contra
    la API: aquí solo se proponen."""
    words = re.sub(r'[^a-z0-9. -]', ' ', (display or '').lower()).replace('-lite', ' lite')
    words = ' '.join(words.split())
    if not words:
        return []
    slug = words.replace(' lite', '-lite').replace(' ', '-')
    candidates = []
    if slug.startswith('nano-banana-'):
        candidates.append('gemini-' + slug)
    elif slug.startswith('veo-'):
        base = slug.replace('-generate', '')
        candidates += [f'{base}-generate-001', f'{base}-generate-preview']
    elif slug.startswith('lyria-'):
        if slug.count('-') == 1:  # «Lyria 3» = el clip de 30 s
            slug += '-clip'
        candidates += [slug + '-preview', slug]
    elif slug.startswith('gemini-'):
        candidates += [slug, slug + '-preview']
    return [item for item in dict.fromkeys(candidates) if capability_of(item)]


# Nombre comercial de Google para mostrar al cliente en «Avanzado» (nunca el id crudo).
_DISPLAY = {'gemini-3-pro-image': 'Nano Banana Pro', 'gemini-3.1-flash-image': 'Nano Banana 2',
            'gemini-3.1-flash-lite-image': 'Nano Banana 2 Lite', 'chirp-3-hd': 'Chirp 3 HD'}
_WORDS = {'tts': 'TTS', 'hd': 'HD'}


def display_name(model: str) -> str:
    """«gemini-4-carbon» -> «Gemini 4 Carbon»; «gemini-nano-banana-3» -> «Nano Banana 3»;
    «veo-3.1-fast-generate-001» -> «Veo 3.1 Fast»; «-preview» -> «(Preview)»."""
    if model in _DISPLAY:
        return _DISPLAY[model]
    words = [word for word in model.split('-') if word not in ('generate', '001')]
    if words[:2] == ['gemini', 'nano']:
        words = words[1:]
    preview = 'preview' in words
    words = [word for word in words if word != 'preview']
    text = ' '.join(_WORDS.get(word, word.capitalize()) for word in words)
    text = text.replace('Flash Lite', 'Flash-Lite')
    return text + (' (Preview)' if preview else '')
