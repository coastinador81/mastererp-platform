"""Estado del clip (motor 090) para la tarjeta del Estudio: solo lectura, sin efectos.

`_clip_status` y `_delivery_reason` salieron de creative_clips_only_quote_route.py el 01-12-2026 (regla de 500
líneas), sin cambios: siguen dando el enum de las rutas `jobs/{job_id}/status` y `jobs/latest`.

`quote_job_status` es la lectura por COTIZACIÓN del paso 5 del vídeo desde texto (dueño, 28-11-2026): la tarjeta
«Para crear» que se guarda con el turno lleva su quoteId, y al recargar recupera con ella su estado sin crear nada.
Además de los estados del trabajo, dice si la cotización sigue valiendo para «Crear» (`quoted`) o hay que pedir el
precio de nuevo (`expired`), y separa el vídeo que Google no llegó a generar (`google_no_video`) de una entrega que
falló (`generated_delivery_failed`), para que la tarjeta no diga que hay un vídeo que no existe (crítica del
escéptico, «estado honesto si Google filtra el vídeo»). Card-safe: solo quoteId, jobId y el estado.
"""
from datetime import datetime, timedelta

from .creative_adoption_reasons import VEO_RESULT_FAILED
from .creative_price_table import quote_priced_with_current_table

# Estado del clip para el sondeo del front (contrato v1.1-FINAL de Frontend-app): enum EXACTO de 5 cadenas.
# El front corta en ready/failed/unconfirmed y reprograma en queued/creating; cualquier otro valor → 502.
# Misma ventana de vigencia que el gate_decider (clips_only_gate._DEFAULT_MAX_AGE): una confirmación vieja
# no cuenta (el precio pudo cambiar; re-confirmar) → el clip queda «unconfirmed», no «queued».
_CONFIRMATION_MAX_AGE = timedelta(hours=1)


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
        confirmation = c.execute(
            '''SELECT source, confirmed_at FROM creative_execution_confirmations
               WHERE user_id=%s AND job_id=%s
               ORDER BY confirmed_at DESC LIMIT 1''',
            (str(user['id']), job_id)).fetchone()
        if (confirmation and confirmation['source'] == 'client_explicit'
                and isinstance(confirmation['confirmed_at'], datetime)
                and confirmation['confirmed_at'].tzinfo is not None
                and confirmation['confirmed_at'] <= now
                and now - confirmation['confirmed_at'] <= _CONFIRMATION_MAX_AGE):
            return 'queued'
        return 'unconfirmed'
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


# Lectura por cotización (paso 5): los estados que puede devolver `quote_job_status`.
QUOTE_JOB_STATES = ('quoted', 'expired', 'unconfirmed', 'queued', 'creating', 'generated_delivery_pending',
                    'generated_delivery_failed', 'google_no_video', 'ready', 'failed')
# El motivo del storage_adopt cuando Google terminó sin vídeo (error de la operación o filtro de contenido, RAI) es
# VEO_RESULT_FAILED, la misma constante con la que lo registra creative_google_adoption_runner.


def quote_job_status(c, user, quote_row: dict, now: datetime) -> dict:
    """Estado de la cotización `quote_row` (ya del usuario y del hilo) y de su trabajo, si lo hay. Solo lee.

    Sin trabajo: `quoted` si «Crear» aún puede aprobarla (sin caducar y con la tabla de precios vigente, lo mismo
    que exige approve_composite_quote a una aprobación nueva) o `expired` si hay que volver a pedir el precio.
    Con trabajo: el estado de `_clip_status`, salvo `google_no_video` cuando Google terminó sin vídeo."""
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
    if status == 'generated_delivery_failed' and _delivery_reason(c, user, job_id) == VEO_RESULT_FAILED:
        status = 'google_no_video'
    return {'quoteId': quote_id, 'status': status, 'jobId': job_id}
