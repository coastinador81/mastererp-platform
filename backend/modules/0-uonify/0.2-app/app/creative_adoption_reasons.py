"""Motivos del paso `storage_adopt` que se leen fuera del runner de adopción: una sola fuente para los dos lados.

Los escribe `creative_google_adoption_runner` en el journal, que los guarda tal cual (cortados a 120) en el
`error_code` del intento y, si el fallo es terminal, también en el del paso; los lee `creative_clips_only_clip_status`
para el estado de la tarjeta del chat. Con un texto copiado a mano en cada lado, un cambio en el runner devolvería la
lectura, sin avisar, a un estado falso (revisión del paso 5, M1). Como `creative_google_dispatch_codes`, no importa nada
del paquete: es dato operativo y no crea ciclos.

Hay dos pruebas, y cada una tiene su lista: que Google dio el vídeo (`VIDEO_LOCATED_REASONS`) y que no lo dio
(`NO_VIDEO_REASONS`). El resto de motivos no prueba nada en ningún sentido: la consulta sin red, un 5xx o un 404 de
Google, el token caído, el tope de intentos o un render lento que agota los reclamos. El coordinador trata esos casos
como recuperables (`_REQUEUEABLE_ADOPTION_ERRORS` y `requeue_failed_internal_step`, que rescata un clip ya generado y
pagado), así que la tarjeta no puede darlo por perdido (H1, revisión del paso 5, ronda 2).
"""

# Motivos que el runner solo registra con la prueba de que Google NO dio el vídeo; la tarjeta los lee como «Sin vídeo»:
# la operación terminó con error o con el filtro de contenido, RAI (terminal); terminó sin un vídeo utilizable (se
# reencola hasta el tope, que guarda claim_limit_reached en el último intento: la prueba queda en los anteriores), o, en
# la recuperación, el staging seguía sin el clip pasada la ventana de render. VEO_POLL_OUTPUT_INVALID también sale con
# una salida que no se puede verificar (más de un vídeo, otro formato o fuera del prefijo); con Veo en un solo mp4 bajo
# el prefijo reservado, es «terminó sin vídeos», que la ficha vertex-veo (§7.3) manda no tratar como incierto. Separar
# los dos casos cambiaría el motivo que se escribe en el ledger: queda para REA. Un motivo nuevo de esta prueba va aquí:
# lo exige tests/test_creative_adoption_video_proof.py.
VEO_RESULT_FAILED = 'veo_result_failed'
VEO_POLL_OUTPUT_INVALID = 'veo_poll_output_invalid'
STAGING_ABSENT_PAST_DEADLINE = 'staging_absent_past_deadline'

NO_VIDEO_REASONS = frozenset({VEO_RESULT_FAILED, VEO_POLL_OUTPUT_INVALID, STAGING_ABSENT_PAST_DEADLINE})

# Motivos que el runner solo registra DESPUÉS de tener localizado el vídeo de Google: la operación terminó con su URI
# bajo el prefijo reservado (adopción normal, `_import_adopt_record`) o el listado de staging encontró el clip
# (recuperación). Son la única prueba, en el ledger, de que el vídeo existe; sin ninguno, la tarjeta no dice «Tu vídeo
# se creó» (revisión del paso 5, ronda 2). Un motivo nuevo de esa fase va aquí: lo exige
# tests/test_creative_adoption_video_proof.py.
PROVIDER_IMPORT_UNKNOWN = 'provider_import_unknown'
PROVIDER_OBJECT_INVALID = 'provider_object_invalid'
IMPORT_BUCKET_UNKNOWN = 'import_bucket_unknown'
IMPORT_INPUT_INVALID = 'import_input_invalid'
ADOPTION_REQUEST_INVALID = 'adoption_request_invalid'
ADOPTION_DESTINATION_CONFLICT = 'adoption_destination_conflict'
ADOPTION_UNKNOWN = 'adoption_unknown'
ADOPTION_BUCKET_UNKNOWN = 'adoption_bucket_unknown'
ADOPTION_INPUT_INVALID = 'adoption_input_invalid'
ADOPTION_UNVERIFIABLE = 'adoption_unverifiable'
ADOPTION_REVISION_CONFLICT = 'adoption_revision_conflict'
ADOPTION_FINALIZE_INVALID = 'adoption_finalize_invalid'
# El rechazo de GCS al adoptar lleva detrás su discriminador: `adoption_rejected:http_<código>:<motivo>[:<campo>[:…]]`.
ADOPTION_REJECTED = 'adoption_rejected'
# Más de un clip bajo el prefijo de staging: hay vídeo, aunque no se adopte ninguno al azar.
STAGING_AMBIGUOUS = 'staging_ambiguous'

VIDEO_LOCATED_REASONS = frozenset({
    PROVIDER_IMPORT_UNKNOWN, PROVIDER_OBJECT_INVALID, IMPORT_BUCKET_UNKNOWN, IMPORT_INPUT_INVALID,
    ADOPTION_REQUEST_INVALID, ADOPTION_DESTINATION_CONFLICT, ADOPTION_UNKNOWN, ADOPTION_BUCKET_UNKNOWN,
    ADOPTION_INPUT_INVALID, ADOPTION_UNVERIFIABLE, ADOPTION_REVISION_CONFLICT, ADOPTION_FINALIZE_INVALID,
    ADOPTION_REJECTED, STAGING_AMBIGUOUS})


def video_located(code: object) -> bool:
    """¿El `error_code` guardado prueba que Google dio el vídeo? Solo los motivos de la fase posterior a localizarlo; el
    rechazo de GCS se reconoce por su prefijo. Cualquier otro (la consulta falló, Google terminó sin vídeo, el staging
    estaba vacío, el tope de reintentos…) no lo prueba."""
    return isinstance(code, str) and (code in VIDEO_LOCATED_REASONS
                                      or code.split(':', 1)[0] == ADOPTION_REJECTED)


def video_absent(code: object) -> bool:
    """¿El `error_code` guardado prueba que Google NO dio el vídeo? Solo los motivos de `NO_VIDEO_REASONS`, exactos:
    el journal guarda el motivo sin el detalle."""
    return isinstance(code, str) and code in NO_VIDEO_REASONS
