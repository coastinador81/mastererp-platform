"""Director del vídeo desde texto: instrucción en inglés en el servidor y resumen en español para la tarjeta."""

from decimal import Decimal
from hashlib import sha256
import json

import pytest

from app.creative_batch_pricing import batch_pricing_readiness
from app.creative_clips_only_text_direction import (
    _AUDIO_RULE, _CAMERA_PHRASES, _LIMITS, ClipsOnlyTextDirectionError,
    TextVideoBrief, _asks_for_minors, compile_clips_only_text_batch,
    parse_text_video_brief, text_video_card_summary)
from app.creative_google_request_loader import google_request_from_snapshot
from app.creative_planning import AUDITED_PROJECT
from app.creative_request_fingerprint import fingerprint, request_snapshot_json
from app.creative_pricing import veo_rate_estimate


BRIEF = {
    'scene': 'A red fox in a snowy pine forest at dawn, wide shot at ground level',
    'action': 'The fox trots across the fresh snow, pauses and sniffs the air',
    'camera': 'follow',
    'style': 'Photorealistic, soft golden dawn light and cold blue shadows',
    'sound': 'Crunching snow, distant birds and a light breeze',
    'ending': 'The fox stops and looks straight at the camera',
    'titleEs': 'Zorro en la nieve',
    'summaryEs': 'Un zorro rojo cruza un bosque nevado al amanecer y se para a mirar a cámara.',
}


def _compile(**changes):
    return compile_clips_only_text_batch({**BRIEF, **changes}, project=AUDITED_PROJECT)


def test_text_brief_compiles_one_audited_text_to_video_request():
    directed = _compile()
    assert len(directed.batch.requests) == 1
    request = directed.batch.requests[0]
    assert request.mode == 'text_to_video'
    assert request.model == 'veo-3.1-fast-generate-001'
    assert request.endpoint == (
        'https://us-central1-aiplatform.googleapis.com/v1/projects/' + AUDITED_PROJECT
        + '/locations/us-central1/publishers/google/models/veo-3.1-fast-generate-001'
        ':predictLongRunning')
    # 8 s, 720p, 16:9, con sonido y sin personas; sin storageUri (lo pone el despacho) ni entradas.
    assert request.body['parameters'] == {
        'sampleCount': 1, 'durationSeconds': 8, 'resolution': '720p', 'aspectRatio': '16:9',
        'generateAudio': True, 'personGeneration': 'allow_adult'}
    assert request.input_manifest == ()
    assert set(request.body['instances'][0]) == {'prompt'}
    assert directed.voiceovers == () and directed.execution_authorized is False
    assert directed.skill_version == 'clips-only-text/3'
    assert len(directed.skill_source_sha256) == 64 and len(directed.strategy_sha256) == 64


def test_prompt_is_english_template_with_limits_and_never_the_card_text():
    prompt = _compile(cameraDetail='Low tracking shot at the height of the fox')\
        .batch.requests[0].body['instances'][0]['prompt']
    assert prompt.startswith('A single continuous 8-second shot with no cuts or transitions.')
    for part in ('Scene: ' + BRIEF['scene'] + '.', 'Action: ' + BRIEF['action'] + '.',
                 'Style: ' + BRIEF['style'] + '.', 'Ending: ' + BRIEF['ending'] + '.',
                 'Sound: ' + BRIEF['sound'] + '. ' + _AUDIO_RULE,
                 'Camera: ' + _CAMERA_PHRASES['follow']
                 + '; Low tracking shot at the height of the fox.'):
        assert part in prompt
    for limit in _LIMITS:
        assert limit in prompt
    assert 'Any person shown is an adult' in prompt and 'No on-screen text' in prompt
    assert BRIEF['titleEs'] not in prompt and BRIEF['summaryEs'] not in prompt
    assert len(prompt) <= 4000


def test_every_camera_move_has_its_server_phrase():
    for camera, phrase in _CAMERA_PHRASES.items():
        prompt = _compile(camera=camera).batch.requests[0].body['instances'][0]['prompt']
        assert 'Camera: ' + phrase + '.' in prompt


def test_shot_direction_records_the_brief_as_one_continuous_silent_shot():
    direction = _compile().directions[0]
    assert direction.unitId == 'shot-01'
    assert direction.framing == BRIEF['scene'] and direction.action == BRIEF['action']
    assert direction.endState == BRIEF['ending'] and direction.sound == BRIEF['sound']
    assert direction.camera == 'follow' and direction.transition == 'continuous'
    assert direction.spokenAudioMode == 'none' and direction.overlayText == []
    assert direction.voiceover is None and direction.dialogue is None


def test_batch_keeps_the_shared_canonical_form_and_prices_8_seconds():
    batch = _compile().batch
    assert (batch.requested_seconds, batch.generated_seconds, batch.trim_seconds) == (8, 8, 0)
    hashes = (fingerprint(batch.requests[0]).sha256,)
    canonical = json.dumps({'project': AUDITED_PROJECT, 'model': 'veo-3.1-fast-generate-001',
                            'requestedSeconds': 8, 'requestHashes': hashes},
                           sort_keys=True, separators=(',', ':'))
    assert batch.request_hashes == hashes
    assert batch.batch_sha256 == sha256(canonical.encode()).hexdigest()
    pricing = batch_pricing_readiness(batch)
    assert pricing.known_generation_component_usd == Decimal('0.80')
    assert pricing.approval_ready is False


def test_worker_rebuilds_the_same_request_from_its_snapshot():
    request = _compile().batch.requests[0]
    rebuilt = google_request_from_snapshot(request_snapshot_json(request),
                                           fingerprint(request).sha256)
    assert (rebuilt.endpoint, rebuilt.body, rebuilt.input_manifest) == (
        request.endpoint, request.body, request.input_manifest)


def test_direction_is_deterministic_and_the_strategy_covers_what_the_client_saw():
    first, again = _compile(), _compile()
    assert first.strategy_sha256 == again.strategy_sha256
    assert first.batch.request_hashes == again.batch.request_hashes
    # El resumen no va a Google (misma petición), pero sí entra en la huella de la dirección.
    other_summary = _compile(summaryEs='Un zorro cruza la nieve y mira a cámara al final.')
    assert other_summary.batch.request_hashes == first.batch.request_hashes
    assert other_summary.strategy_sha256 != first.strategy_sha256
    other_scene = _compile(scene='A white owl on a snowy branch at night, close-up')
    assert other_scene.batch.request_hashes != first.batch.request_hashes


def test_card_summary_is_only_the_spanish_title_and_summary():
    summary = text_video_card_summary(BRIEF)
    assert (summary.title, summary.summary) == (BRIEF['titleEs'], BRIEF['summaryEs'])


def test_text_is_normalised_before_measuring():
    parsed = parse_text_video_brief({**BRIEF, 'scene': '  A red fox \n\n in a   snowy forest  '})
    assert parsed.scene == 'A red fox in a snowy forest'
    with pytest.raises(ClipsOnlyTextDirectionError, match='titleEs'):
        parse_text_video_brief({**BRIEF, 'titleEs': ' a  \n '})


def test_empty_camera_detail_counts_as_not_given():
    for value in ('   ', '', None):
        assert parse_text_video_brief({**BRIEF, 'cameraDetail': value}).cameraDetail is None
    prompt = _compile(cameraDetail='').batch.requests[0].body['instances'][0]['prompt']
    assert 'Camera: ' + _CAMERA_PHRASES['follow'] + '.' in prompt


@pytest.mark.parametrize('changes', [
    {'aspectRatio': '1:1'},
    {'durationSeconds': 5},                          # solo 4, 6 u 8 s
    {'camera': 'drone'},
    {'scene': 'short'},
    {'action': 'x' * 641},
    {'summaryEs': 'y' * 121},
    {'cameraDetail': 'tilt'},
    {'scene': 'A fox, see https://example.com/fox for the look'},
    {'sound': 'Wind like the file at gs://bucket/sound.wav plays'},
    {'summaryEs': 'Resumen con huella ' + 'a' * 64},
    {'summaryEs': 'Vídeo con veo-3.1-fast-generate-001 en la nieve'},
    {'titleEs': 'Zorro con Veo 3.1 Fast'},
    {'ending': 'The fox stops\x00 and looks at the camera'},
    {'style': 'Photorealistic​ with soft light'},
])
def test_invalid_briefs_fail_closed(changes):
    with pytest.raises(ClipsOnlyTextDirectionError):
        _compile(**changes)


def test_missing_fields_and_wrong_types_fail_closed():
    for field in ('scene', 'action', 'camera', 'style', 'sound', 'ending', 'titleEs', 'summaryEs'):
        brief = dict(BRIEF)
        del brief[field]
        with pytest.raises(ClipsOnlyTextDirectionError, match=field):
            compile_clips_only_text_batch(brief, project=AUDITED_PROJECT)
    with pytest.raises(ClipsOnlyTextDirectionError):
        compile_clips_only_text_batch({**BRIEF, 'scene': 12345678}, project=AUDITED_PROJECT)
    with pytest.raises(ClipsOnlyTextDirectionError):
        compile_clips_only_text_batch(['not', 'a', 'brief'], project=AUDITED_PROJECT)


def test_error_message_names_fields_without_echoing_values():
    with pytest.raises(ClipsOnlyTextDirectionError) as caught:
        _compile(summaryEs='Mira https://example.com/privado para el vídeo')
    assert 'summaryEs' in str(caught.value)
    assert 'example.com' not in str(caught.value) and 'privado' not in str(caught.value)
    assert caught.value.fields == {'summaryEs': 'invalid'}


def test_each_failing_field_carries_a_closed_reason_and_never_its_value():
    brief = {**BRIEF, 'action': 'x' * 641, 'ending': 'short', 'una clave https://example.com': 'valor'}
    del brief['sound']
    with pytest.raises(ClipsOnlyTextDirectionError) as caught:
        parse_text_video_brief(brief)
    assert caught.value.fields == {'action': 'too_long', 'brief': 'not_allowed', 'ending': 'too_short',
                                   'sound': 'missing'}
    assert 'example.com' not in str(caught.value) and 'valor' not in str(caught.value)
    with pytest.raises(ClipsOnlyTextDirectionError) as caught:
        parse_text_video_brief(['no', 'es', 'un', 'brief'])
    assert caught.value.fields == {'brief': 'invalid'}


# --- M1: los textos de la tarjeta se miden como la interfaz (estudioCard.ts: `text.length`, unidades UTF-16).
@pytest.mark.parametrize('field, limit', [('summaryEs', 120), ('titleEs', 80)])
def test_card_texts_are_measured_in_utf16_units_like_the_interface(field, limit):
    fits = '\U0001F98A ' + 'z' * (limit - 3)            # el zorro cuenta 2: limit - 1 puntos de código
    assert len(fits) == limit - 1 and len(fits.encode('utf-16-le')) // 2 == limit
    assert getattr(parse_text_video_brief({**BRIEF, field: fits}), field) == fits
    # limit puntos de código pasan el max_length de pydantic, pero en la interfaz miden limit + 1.
    with pytest.raises(ClipsOnlyTextDirectionError) as caught:
        parse_text_video_brief({**BRIEF, field: fits + 'z'})
    assert caught.value.fields == {field: 'too_long'}


# --- 11-12-2026: personas adultas sí (manos, muñeca, personajes); niños y menores no. personGeneration='allow_adult'.
@pytest.mark.parametrize('field, text', [
    ('scene', 'A girl walks her dog on a sunny beach'),
    ('style', 'Warm home video look, children playing'),
    ('ending', "A boy’s hand takes the bottle from the shelf"),
    ('cameraDetail', 'Over the shoulder of a teenager who reads'),
    ('scene', 'There are no adults. A baby holds a cup.'),
    ('scene', 'With no wind, a kid flies a kite on the hill'),
])
def test_a_brief_that_asks_for_minors_fails_closed_naming_only_the_field(field, text):
    with pytest.raises(ClipsOnlyTextDirectionError) as caught:
        _compile(**{field: text})
    assert caught.value.fields == {field: 'minors'}
    assert text not in str(caught.value)


def test_every_field_with_minors_is_named_and_the_spanish_card_text_is_not_checked():
    with pytest.raises(ClipsOnlyTextDirectionError) as caught:
        _compile(scene='A boy on a red bicycle', action='A girl waves at the camera from the street')
    assert caught.value.fields == {'action': 'minors', 'scene': 'minors'}
    assert _compile(summaryEs='Un reloj para niños sobre mármol blanco, con luz suave.').batch.requests


@pytest.mark.parametrize('text', [
    'A woman walks her dog on a sunny beach',
    'Two hands knead bread dough on a wooden table',
    'Close-up of a man’s wrist wearing the watch as he adjusts his cuff',
    'A crowd of adults cheers in the distance',
    'An empty park with no children or animals',
    "A kids' backpack and a girls' dress on a wooden bench",
    'A baby-blue vase on white marble',
])
def test_adults_and_body_parts_are_accepted(text):
    assert _asks_for_minors(text) is False
    assert _compile(scene=text).batch.requests[0].mode == 'text_to_video'


def test_the_base_brief_does_not_ask_for_minors():
    for field in ('scene', 'action', 'style', 'sound', 'ending'):
        assert _asks_for_minors(BRIEF[field]) is False


def test_only_the_audited_project_can_compile():
    with pytest.raises(ClipsOnlyTextDirectionError, match='proyecto'):
        compile_clips_only_text_batch(BRIEF, project='otro-proyecto-123')


def test_parsed_brief_is_accepted_as_is():
    parsed = TextVideoBrief.model_validate(BRIEF)
    assert parse_text_video_brief(parsed) is parsed
    assert compile_clips_only_text_batch(parsed, project=AUDITED_PROJECT).strategy_sha256 == \
        _compile().strategy_sha256


@pytest.mark.parametrize('seconds', [4, 6, 8])
def test_the_client_picks_4_6_or_8_seconds_per_shot(seconds):
    directed = compile_clips_only_text_batch({**BRIEF, 'durationSeconds': seconds, 'aspectRatio': '9:16'},
                                             project=AUDITED_PROJECT)
    request = directed.batch.requests[0]
    assert request.body['parameters']['durationSeconds'] == seconds
    assert request.body['parameters']['aspectRatio'] == '9:16'
    assert directed.batch.requested_seconds == seconds
    assert request.body['instances'][0]['prompt'].startswith(f'A single continuous {seconds}-second shot')
    assert veo_rate_estimate(request).seconds == seconds
