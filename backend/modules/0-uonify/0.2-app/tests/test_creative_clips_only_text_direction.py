"""Director del vídeo desde texto: instrucción en inglés en el servidor y resumen en español para la tarjeta."""

from decimal import Decimal
from hashlib import sha256
import json

import pytest

from app.creative_batch_pricing import batch_pricing_readiness
from app.creative_clips_only_text_direction import (
    _AUDIO_RULE, _CAMERA_PHRASES, _LIMITS, ClipsOnlyTextDirectionError,
    TextVideoBrief, compile_clips_only_text_batch, parse_text_video_brief,
    text_video_card_summary)
from app.creative_google_request_loader import google_request_from_snapshot
from app.creative_planning import AUDITED_PROJECT
from app.creative_request_fingerprint import fingerprint, request_snapshot_json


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
        'generateAudio': True, 'personGeneration': 'disallow'}
    assert request.input_manifest == ()
    assert set(request.body['instances'][0]) == {'prompt'}
    assert directed.voiceovers == () and directed.execution_authorized is False
    assert directed.skill_version == 'clips-only-text/1'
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
    assert 'No people' in prompt and 'No on-screen text' in prompt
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
    {'aspectRatio': '9:16'},                         # solo 16:9 por ahora
    {'aspectRatio': '1:1'},
    {'durationSeconds': 6},                          # 8 s fijo: no hay campo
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


def test_only_the_audited_project_can_compile():
    with pytest.raises(ClipsOnlyTextDirectionError, match='proyecto'):
        compile_clips_only_text_batch(BRIEF, project='otro-proyecto-123')


def test_parsed_brief_is_accepted_as_is():
    parsed = TextVideoBrief.model_validate(BRIEF)
    assert parse_text_video_brief(parsed) is parsed
    assert compile_clips_only_text_batch(parsed, project=AUDITED_PROJECT).strategy_sha256 == \
        _compile().strategy_sha256
