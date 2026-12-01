"""Motivos del paso `storage_adopt` que se leen fuera del runner de adopción: una sola fuente para los dos lados.

Los escribe `creative_google_adoption_runner` en el journal, que los guarda tal cual (cortados a 120) en el
`error_code` del intento y, si el fallo es terminal, también en el del paso; los lee `creative_clips_only_clip_status`
para el estado de la tarjeta del chat. Con un texto copiado a mano en cada lado, un cambio en el runner devolvería la
lectura, sin avisar, a un estado falso (revisión del paso 5, M1). Como `creative_google_dispatch_codes`, no importa nada
del paquete: es dato operativo y no crea ciclos.
"""

# Google terminó la operación sin vídeo (error de la operación o filtro de contenido, RAI): no hay nada que entregar.
VEO_RESULT_FAILED = 'veo_result_failed'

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
    estaba vacío, el tope de reintentos…) no prueba nada."""
    return isinstance(code, str) and (code in VIDEO_LOCATED_REASONS
                                      or code.split(':', 1)[0] == ADOPTION_REJECTED)
