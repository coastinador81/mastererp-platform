"""Estado del clip (motor 090) para la tarjeta del Estudio: solo lectura, sin efectos.

`_clip_status` y `_delivery_reason` salieron de creative_clips_only_quote_route.py el 01-12-2026 (regla de 500
líneas), sin cambios de comportamiento: siguen dando el enum de las rutas `jobs/{job_id}/status` y `jobs/latest`. La
lectura de la confirmación está en `_latest_confirmation` y `_confirmation_open` (la misma consulta y la misma regla,
con la constante de quien la escribe), que también usa la lectura por cotización.

`quote_job_status` es la lectura por COTIZACIÓN del paso 5 del vídeo desde texto (dueño, 28-11-2026): la tarjeta
«Para crear» que se guarda con el turno lleva su quoteId, y al recargar recupera con ella su estado sin crear nada.
Además de los estados del trabajo, dice si la cotización sigue valiendo para «Crear» (`quoted`) o hay que pedir el
precio de nuevo (`expired`), da `failed` si la confirmación caducó sin despacho (no hubo gasto), y separa el vídeo que
Google no llegó a dar (`google_no_video`) de una entrega que falló (`generated_delivery_failed`). La tarjeta no dice
«Tu vídeo se creó» de un vídeo que no existe (crítica del escéptico, «estado honesto si Google filtra el vídeo»), ni
«Sin vídeo» de uno pagado que puede existir y recuperarse: `google_no_video` solo con la prueba de que Google no lo dio
(revisión del paso 5, ronda 2, M1 y H1). Card-safe: solo quoteId, jobId y el estado. Solo lee.
"""
from datetime import datetime, timedelta

from .creative_adoption_reasons import video_absent, video_located
from .creative_clips_only_confirmation import CONFIRMATION_SOURCE
from .creative_price_table import quote_priced_with_current_table

# Estado del clip para el sondeo del front (contrato v1.1-FINAL de Frontend-app): enum EXACTO de 5 cadenas.
# El front corta en ready/failed/unconfirmed y reprograma en queued/creating; cualquier otro valor → 502.
# Misma ventana de vigencia que el gate_decider (el `gate_max_age` con que lo arma build_clips_only_real_handlers y el
# _DEFAULT_MAX_AGE del gate; lo fija tests/test_creative_clips_only_quote_job.py): una confirmación vieja no cuenta (el
# precio pudo cambiar; re-confirmar) → el clip queda «unconfirmed», no «queued».
_CONFIRMATION_MAX_AGE = timedelta(hours=1)

# Pieza atascada (dueño, 11-12-2026, boceto v3): un trabajo que sigue «creándose» horas después de crearse no va a
# terminar solo (un vídeo de Veo tarda minutos). La lectura por cotización lo da como `stalled` para que la Biblioteca
# deje de prometer «te aviso al terminar» y el cliente pueda borrarlo. No afirma si hubo gasto: solo que no terminó.
STALLED_AFTER = timedelta(hours=2)


def _latest_confirmation(c, user, job_id: str):
    return c.execute(
        '''SELECT source, confirmed_at FROM creative_execution_confirmations
           WHERE user_id=%s AND job_id=%s
           ORDER BY confirmed_at DESC LIMIT 1''',
        (str(user['id']), job_id)).fetchone()


def _confirmation_open(confirmation, now: datetime) -> bool:
    """La confirmación abre hoy el gate: la escribió el clic del cliente, no es futura y no pasa de la ventana."""
    confirmed_at = confirmation['confirmed_at'] if confirmation else None
    return bool(confirmation and confirmation['source'] == CONFIRMATION_SOURCE
                and isinstance(confirmed_at, datetime) and confirmed_at.tzinfo is not None
                and confirmed_at <= now and now - confirmed_at <= _CONFIRMATION_MAX_AGE)


def _clip_status(c, user, job_id: str, now: datetime) -> str:
    """Mapea el job 090 al enum de 6 del front (card-safe: NO expone ids/coste/url/hashes). F10 (estado
    HONESTO): si hubo un POST real (google_generation 'succeeded' con un intento succeeded que fijó
    provider_started_at) el estado JAMÁS es 'failed'/«sin coste» aunque el job haya fallado — es
    `generated_delivery_pending` (adopción en curso) o `generated_delivery_failed` (adopción terminal
    fallida). succeeded→ready; (SIN POST) failed/cancelled→failed [pre-POST, 0€]; running/unknown→creating;
    held/queued→queued si confirmación client_explicit vigente, si no unconfirmed. Fail-closed: desconocido
    →queued (ni termina el sondeo ni declara un fallo falso)."""
    row = c.execute(
        '''SELECT status FROM creative_execution_jobs
           WHERE user_id=%s AND id=%s''', (str(user['id']), job_id)).fetchone()
    status = row['status'] if row else None
    if status == 'succeeded':
        return 'ready'
    # F10: ¿hubo POST real (clip generado y COBRADO)? google_generation 'succeeded' con un intento
    # 'succeeded' que fijó provider_started_at. Si sí, el estado honesto depende de la ADOPCIÓN; NUNCA
    # 'failed'/«sin coste» tras un POST (regla dura).
    generated = c.execute(
        '''SELECT 1 FROM creative_execution_steps g
           JOIN creative_execution_attempts a ON a.user_id=g.user_id
             AND a.job_id=g.job_id AND a.step_id=g.step_id
           WHERE g.user_id=%s AND g.job_id=%s AND g.kind='google_generation'
             AND g.status='succeeded' AND a.status='succeeded'
             AND a.provider_started_at IS NOT NULL LIMIT 1''',
        (str(user['id']), job_id)).fetchone()
    if generated:
        adopt = c.execute(
            '''SELECT status FROM creative_execution_steps
               WHERE user_id=%s AND job_id=%s AND kind='storage_adopt' ''',
            (str(user['id']), job_id)).fetchone()
        adopt_status = adopt['status'] if adopt else None
        if adopt_status == 'succeeded':
            return 'ready'
        if adopt_status in ('failed', 'unknown', 'cancelled'):
            return 'generated_delivery_failed'
        return 'generated_delivery_pending'
    if status in ('failed', 'cancelled'):
        return 'failed'
    if status in ('running', 'unknown'):
        return 'creating'
    if status in ('held', 'queued'):
        return 'queued' if _confirmation_open(_latest_confirmation(c, user, job_id), now) else 'unconfirmed'
    return 'queued'


# F10: compuerta D-PROTECCIÓN del deliveryReason — solo [a-z0-9_:] (identificadores del discriminador:
# adoption_rejected:http_400:invalid:name, claim_limit_reached, veo_poll_*…). RECHAZA '/', '-', mayúsculas,
# espacios, símbolos → ni gs://, ni uuid/project-id (llevan '-'), ni USD/hash pueden filtrarse.
_SAFE_REASON_CHARS = frozenset('abcdefghijklmnopqrstuvwxyz0123456789_:')


def _delivery_reason(c, user, job_id: str) -> str | None:
    """F10: error_code card-safe del storage_adopt para `generated_delivery_failed` (lo usa F11a; la UI NO
    lo muestra). Solo se devuelve si pasa la compuerta _SAFE_REASON_CHARS (≤80, [a-z0-9_:]); si no, None
    (fail-safe: nunca filtra ruta/uuid)."""
    adopt = c.execute(
        '''SELECT error_code FROM creative_execution_steps
           WHERE user_id=%s AND job_id=%s AND kind='storage_adopt' ''',
        (str(user['id']), job_id)).fetchone()
    code = adopt['error_code'] if adopt else None
    if (isinstance(code, str) and 0 < len(code) <= 80
            and all(ch in _SAFE_REASON_CHARS for ch in code)):
        return code
    return None


# Lectura por cotización (paso 5): los estados que puede devolver `quote_job_status`. `quoted` y `expired` nunca llevan
# jobId (la web de la tarjeta lo exige así); el resto, siempre.
QUOTE_JOB_STATES = ('quoted', 'expired', 'unconfirmed', 'queued', 'creating',
                    'generated_delivery_pending', 'generated_delivery_failed', 'google_no_video', 'ready', 'failed')


def _confirmation_lapsed(confirmation, now: datetime) -> bool:
    """La confirmación ya no abrirá nunca el gate: se escribe una sola vez (confirmations no la renueva, ON CONFLICT DO
    NOTHING) y el gate solo la acepta del clic del cliente y durante `_CONFIRMATION_MAX_AGE`. Una futura aún no ha
    caducado."""
    if not confirmation:
        return False
    confirmed_at = confirmation['confirmed_at']
    if (confirmation['source'] != CONFIRMATION_SOURCE or not isinstance(confirmed_at, datetime)
            or confirmed_at.tzinfo is None):
        return True
    return now - confirmed_at > _CONFIRMATION_MAX_AGE


def _google_gave_no_video(c, user, job_id: str) -> bool:
    """¿Hay prueba de que Google NO dio el vídeo, y ninguna de que lo diera? Algún intento de la adopción acabó con un
    motivo de `NO_VIDEO_REASONS` y ninguno con uno de `VIDEO_LOCATED_REASONS` (creative_adoption_reasons). Los intentos
    guardan el motivo de cada vuelta, también el de los reencolados; el paso, solo el último (p. ej.,
    `claim_limit_reached`). Sin prueba en ningún sentido, no: ese clip pagado puede existir y recuperarse."""
    rows = c.execute(
        '''SELECT a.error_code FROM creative_execution_attempts a
           JOIN creative_execution_steps s ON s.user_id=a.user_id
             AND s.job_id=a.job_id AND s.step_id=a.step_id
           WHERE a.user_id=%s AND a.job_id=%s AND s.kind='storage_adopt' ''',
        (str(user['id']), job_id)).fetchall()
    codes = [row['error_code'] for row in rows]
    return any(video_absent(code) for code in codes) and not any(video_located(code) for code in codes)


def _created_at(c, user, job_id: str):
    row = c.execute(
        '''SELECT created_at FROM creative_execution_jobs
           WHERE user_id=%s AND id=%s''', (str(user['id']), job_id)).fetchone()
    return row['created_at'] if row else None


def _stalled(created_at, now: datetime) -> bool:
    return isinstance(created_at, datetime) and created_at.tzinfo is not None and now - created_at > STALLED_AFTER


# Piezas que Google entrega en la misma llamada (sin operación que sondear después). 15-12-2026 (ai-dev): una imagen
# cuyo trabajo acabó `unknown` (Google respondió 5xx dos veces o se cortó) nunca va a llegar; la tarjeta seguía
# «creándose» hasta STALLED_AFTER. Se da por «No terminó» en cuanto el trabajo termina así. Nada afirma sobre el coste.
SYNCHRONOUS_KINDS = frozenset({'image_generation', 'voice_generation', 'music_generation'})


def _synchronous_unknown(c, user, job_id: str, quote_row: dict) -> bool:
    operations = (((quote_row.get('quote_snapshot') or {}).get('execution') or {}).get('requestOperations') or [])
    kind = operations[0].get('kind') if operations and isinstance(operations[0], dict) else None
    if kind not in SYNCHRONOUS_KINDS:
        return False
    row = c.execute(
        '''SELECT status, finished_at FROM creative_execution_jobs
           WHERE user_id=%s AND id=%s''', (str(user['id']), job_id)).fetchone()
    return bool(row and row['status'] == 'unknown' and row['finished_at'] is not None)


def quote_job_status(c, user, quote_row: dict, now: datetime) -> dict:
    """Estado de la cotización `quote_row` (ya del usuario y del hilo) y de su trabajo, si lo hay. Solo lee.

    Sin trabajo: `quoted` si «Crear» aún puede aprobarla (sin caducar y con la tabla de precios vigente, lo mismo
    que exige approve_composite_quote a una aprobación nueva) o `expired` si hay que volver a pedir el precio.
    Con trabajo, el estado de `_clip_status`, salvo tres casos (revisión del paso 5, ronda 2):
      * autorizada, nada despachado y una confirmación que ya no abrirá el gate → `failed`, con los mismos campos que
        cualquier fallo antes de llamar a Google: terminal y sin coste, porque el trabajo nunca se despachó y «Crear»
        no renueva la confirmación;
      * autorizada, nada despachado, sin confirmar y la cotización caducada → `expired`, sin jobId: el reintento de
        «Crear» daría 400 (hold_execution_graph y la admisión exigen la cotización vigente);
      * hubo POST y la adopción falló con la prueba de que Google no dio el vídeo, y ninguna de que lo diera →
        `google_no_video`, nunca `generated_delivery_failed`, que la tarjeta pinta como «Tu vídeo se creó · Guardado
        pendiente». Sin prueba en ningún sentido (la consulta sin red, un 5xx o un 404, el token caído, el tope de
        intentos tras un render lento…) sigue `generated_delivery_failed`, con «Comprobar de nuevo»: el clip pagado
        puede existir, y el operador lo recupera con requeue_failed_internal_step (coordinador)."""
    quote_id = str(quote_row['id'])
    job = c.execute(
        '''SELECT j.id FROM creative_execution_approvals a
           JOIN creative_execution_jobs j ON j.user_id=a.user_id AND j.approval_id=a.id
           WHERE a.user_id=%s AND a.quote_id=%s''',
        (str(user['id']), quote_id)).fetchone()
    if not job:
        current = (quote_row['expires_at'] > now
                   and quote_priced_with_current_table(quote_row['quote_snapshot']))
        return {'quoteId': quote_id, 'status': 'quoted' if current else 'expired'}
    job_id = str(job['id'])
    status = _clip_status(c, user, job_id, now)
    if status == 'unconfirmed':
        if _confirmation_lapsed(_latest_confirmation(c, user, job_id), now):
            status = 'failed'
        elif quote_row['expires_at'] <= now:
            return {'quoteId': quote_id, 'status': 'expired'}
    elif status == 'generated_delivery_failed' and _google_gave_no_video(c, user, job_id):
        status = 'google_no_video'
    elif status == 'creating' and (_stalled(_created_at(c, user, job_id), now)
                                   or _synchronous_unknown(c, user, job_id, quote_row)):
        status = 'stalled'
    return {'quoteId': quote_id, 'status': status, 'jobId': job_id}
