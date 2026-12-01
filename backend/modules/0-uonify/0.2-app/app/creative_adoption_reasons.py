"""Motivos del paso `storage_adopt` que se leen fuera del runner de adopción: una sola fuente para los dos lados.

Los escribe `creative_google_adoption_runner` en el journal, que los guarda tal cual en
`creative_execution_steps.error_code`, y los lee `creative_clips_only_clip_status` para el estado de la tarjeta del
chat. Con un texto copiado a mano en cada lado, un cambio en el runner devolvería la lectura, sin avisar, a
`generated_delivery_failed` («Guardado pendiente») de un vídeo que no existe (revisión del paso 5, M1). Como
`creative_google_dispatch_codes`, no importa nada del paquete: es dato operativo y no crea ciclos.
"""

# Google terminó la operación sin vídeo (error de la operación o filtro de contenido, RAI): no hay nada que entregar
# y la tarjeta lo dice como `google_no_video`.
VEO_RESULT_FAILED = 'veo_result_failed'
