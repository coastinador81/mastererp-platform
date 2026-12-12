"""Modelos elegibles en Estudio, como en Flow (12-12-2026): «Auto (Uony)» primero y solo los que se pueden crear."""
from app import creative_estudio_models as models
from app.creative_clips_only_text_direction import text_video_model
from app.creative_estudio_image import image_model, image_models


def test_cada_tipo_empieza_por_auto_y_solo_lista_lo_que_se_puede_crear():
    for kind in models.KINDS:
        options = models.options(kind)
        assert options[0]['id'] == 'auto' and options[0]['name'] == 'Auto (Uony)'
        assert [o['id'] for o in options[1:]] and {o['id'] for o in options[1:]} == set(models.creatable(kind))
        assert all(o['purpose'] for o in options)
    image = [o['id'] for o in models.options('image')]
    assert image[1] == 'gemini-nano-banana-3'  # la generación más avanzada, primero
    video = {o['id']: o for o in models.options('video')}
    assert video['veo-3.1-generate-001']['durations'] == [4, 6, 8]
    assert float(video['veo-3.1-generate-001']['estimateEur']) > float(video['veo-3.1-fast-generate-001']['estimateEur'])


def test_el_modelo_elegido_manda_y_uno_desconocido_vuelve_a_auto():
    for model in image_models():
        assert image_model('media', model) == model
    assert image_model('media', 'gemini-9-image') == image_model('media')
    assert text_video_model('media', 'veo-3.1-generate-001') == 'veo-3.1-generate-001'
    assert text_video_model('media', 'veo-9') == text_video_model('media')
    assert models.valid_model('image', 'auto') and not models.valid_model('image', 'veo-3.1-generate-001')
