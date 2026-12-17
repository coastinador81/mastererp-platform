"""Herramienta de Uony (solo lectura): en qué punto están las piezas del Estudio de este hilo (10-12-2026).

Es la base del «piloto automático» que pidió la dueña: Uony pregunta si lo hace todo él o si el cliente elige los
modelos en cada fase, ofrece el alcance (fotos, storyboard, vídeo, voz en off, música, montaje…) y encadena las
fases. Para saber cuál toca después, Uony consulta aquí las piezas que ya preparó en el hilo Estudio dedicado y su
estado real (esperando «Crear», creándose, lista, fallida…). Solo lee: no cotiza, no autoriza y no gasta. El gasto
sigue siendo el clic «Crear» del cliente en cada tarjeta.

D-PROTECCIÓN: al modelo solo va el tipo de pieza en español, su estado y el orden. Ni ids de modelo, ni importes, ni
ids internos.
"""
from __future__ import annotations

from datetime import datetime, timezone

from .creative_clips_only_clip_status import quote_job_status
from .creative_clips_only_plan_bootstrap import estudio_clip_thread_id

TOOL_NAME = 'get_estudio_progress'
_LIMIT = 12

DECLARATION = {
    'name': TOOL_NAME,
    'description': (
        'Consulta, solo para leer, las piezas del Estudio que ya preparaste en esta conversación (imagen, vídeo, voz '
        'en off o música) y en qué estado está cada una: esperando que el cliente pulse «Crear», creándose, lista, '
        'no creada o caducada. Úsala en el piloto automático para decidir la siguiente fase y para contarle al '
        'cliente cómo va. No crea ni gasta nada.'),
    'parameters': {'type': 'OBJECT', 'properties': {}},
}

_KINDS = {'text_to_video': 'vídeo', 'reference_to_video': 'vídeo', 'video_generation': 'vídeo',
          'image_generation': 'imagen', 'voice_generation': 'voz en off', 'music_generation': 'música'}
_STATES = {
    'quoted': 'esperando su aprobación (un sí en el chat o «Crear»)', 'creating': 'creándose',
    'generated_delivery_pending': 'creada, guardándose en su Drive', 'expired': 'precio caducado: hay que volver a prepararla',
    'unconfirmed': 'esperando su confirmación', 'queued': 'creándose', 'running': 'creándose',
    'generating': 'creándose', 'adopting': 'guardándose', 'delivering': 'guardándose en su Drive',
    'ready': 'lista y guardada en su Drive', 'failed': 'no creada, sin coste',
    'google_no_video': 'Google no la entregó, sin coste',
    'generated_delivery_failed': 'creada, guardado en Drive pendiente',
    'stalled': 'no terminó; puede borrarla y pedirla otra vez',
}


def _kind(snapshot) -> str:
    operations = ((snapshot or {}).get('execution') or {}).get('requestOperations') or []
    kind = operations[0].get('kind') if operations and isinstance(operations[0], dict) else None
    return _KINDS.get(kind, 'vídeo' if kind and 'video' in str(kind) else 'pieza')


class EstudioProgressTools:
    """Lectura de las piezas del hilo. Cerrada hasta que el worker la habilita (turno escrito y lista piloto)."""

    def __init__(self, database, user, thread_id):
        self.database, self.user = database, user
        self.thread_id = thread_id if isinstance(thread_id, str) and thread_id else None
        self.enabled = False

    def enable(self, settings, user) -> None:
        self.enabled = str(user['id']) in getattr(settings, 'creative_upload_pilot_user_ids', ())

    def call(self, args) -> dict:
        if args not in ({}, None):
            return {'error': 'invalid_tool', 'message': 'Esta consulta no recibe argumentos.'}
        if not self.enabled or not self.thread_id:
            return {'error': 'not_available', 'message': 'El Estudio no está disponible en esta conversación.'}
        now = datetime.now(timezone.utc)
        thread = estudio_clip_thread_id(self.thread_id)  # El orden de emisión: expires_at = emisión + vigencia fija.
        with self.database.connect() as c:
            rows = c.execute(
                '''SELECT id, expires_at, quote_snapshot FROM creative_execution_quotes
                   WHERE user_id=%s AND thread_id=%s ORDER BY expires_at DESC LIMIT %s''',
                (str(self.user['id']), thread, _LIMIT)).fetchall()
            pieces = []
            for row in reversed(rows):
                status = quote_job_status(c, self.user, row, now)['status']
                pieces.append({'order': len(pieces) + 1, 'kind': _kind(row['quote_snapshot']),
                               'state': _STATES.get(status, 'en curso')})
        return {'pieces': pieces, 'count': len(pieces)}
