"""The written agent's model: its call budget, retries, attempt log and live text.

Moved out of uony_adk_agent in lote 8 (≤500 lines; uony_adk_agent re-exports
it). One logical call is `_call`, with the lote 6 retries; one HTTP attempt is
`_attempt`.

F1-S («Consultor google», revisiones/20261022-VEREDICTO-LOTE8-1B-F1S.md): with
a LiveText whose turn may show text, an attempt streams inside this class only
(no RunConfig SSE). ADK still gets one response: the aggregate, made what the
unary reply would have been (LlmResponse.create), so after_model, LastCall,
max_llm_calls and the empty-reply policy do not change. httpx gives a stream
no total limit, so the attempt has its own: the first chunk within the
attempt's timeout (20 s), all of it within the deadline (60 s), whose rest is
also its X-Server-Timeout. An attempt that already showed text is never sent
again (D, AI-17): the text goes and the call ends failed, capa 2 as today.
"""
import asyncio
import logging
import time
from contextlib import aclosing

from google.adk.features import FeatureName, is_feature_enabled
from google.adk.models.google_llm import Gemini
from google.genai import types
from pydantic import PrivateAttr

from .google_cloud_provider import CloudError
from .uony_call_policy import (NOT_CONSUMED, StreamTimeout, backoff_seconds, error_kind,
                               http_code, invalid, retry_kind)
from .uony_conversation_queue import LeaseLost
from .uony_last_call import visible_text

logger = logging.getLogger('app.uony_adk_agent')
# Relevo (11-12-2026): Gemini 4 en Vertex se queda a veces sin empezar a responder
# por falta de capacidad (medido en el proyecto: Carbon 4 de 6 llamadas sin nada en
# 30 s, Neon 4-23 s; 3.5 Flash 2 s siempre). Si la PRIMERA llamada del turno no da
# su primer trozo en RELAY_FIRST_CHUNK_MS, se repite con RELAY_MODEL, y el resto del
# turno sigue en él (las firmas de pensamiento son de un modelo). Solo la primera
# llamada: después ya hay contenido del modelo lento en la conversación.
RELAY_MODEL = 'gemini-3.5-flash'
RELAY_FIRST_CHUNK_MS = 20_000  # 11-12 noche: medido 4-16 s cuando Google tiene capacidad.
RELAY_FAMILIES = ('gemini-4-',)


# Arranque rápido (11-12-2026, hilo «Uony tan rápido como Gemini»): en ai-dev, Flash en
# `global` da su primer trozo en 1,7-3,3 s, pero algunas llamadas se quedan 17-20 s sin
# empezar (capacidad compartida de Vertex). Si el PRIMER intento de una llamada de Flash no
# empieza en QUICK_FIRST_CHUNK_MS, se repite al momento, sin pausa; el reintento tiene el
# plazo normal. No toca el relevo de Gemini 4 (RELAY_*), que va antes.
QUICK_FIRST_CHUNK_MS = 8_000
QUICK_FIRST_CHUNK_MODELS = frozenset({'gemini-3.5-flash', 'gemini-3.5-flash-lite',
                                      'gemini-3.8-flash'})

# Relevo entre Flash (15-12-2026, ai-dev: 3.8 Flash dio 504 en la última llamada y el turno se perdió). Un fallo
# pasajero de Google (5xx, 429, red) en una llamada de Flash pasa al otro Flash, que tiene su propia capacidad, al
# momento y sin pausa; el resto del turno sigue en él. Misma calidad; nunca a Lite. No toca el arranque rápido.
FLASH_RELAY = {'gemini-3.8-flash': 'gemini-3.5-flash', 'gemini-3.5-flash': 'gemini-3.8-flash'}

SKIP_SIGNATURE = b'skip_thought_signature_validator'


def needs_relay(model):
    return isinstance(model, str) and model.startswith(RELAY_FAMILIES)


def foreign_signatures(contents):
    """Signed parts of the slow model keep a signature the relay model accepts."""
    for content in contents or ():
        for part in getattr(content, 'parts', None) or ():
            if getattr(part, 'thought_signature', None):
                part.thought_signature = SKIP_SIGNATURE


def progressive():
    """REA (22-10-2026): ADK keeps a stream's function calls in its aggregate
    only in its progressive SSE mode (experimental, on by default). Without it
    nothing streams: the turn takes the unary path, as before lote 8."""
    return is_feature_enabled(FeatureName.PROGRESSIVE_SSE_STREAMING)


def unary(response):
    """The stream's aggregate as the unary reply: a finish reason with content
    is no error there (MAX_TOKENS stays a valid partial answer, lote 7 C3)."""
    if response is None:
        raise invalid('no_response')
    if (response.content and response.content.parts and response.error_code is not None
            and response.error_code == response.finish_reason):
        response.error_code = response.error_message = None
    return response


def _forces_function_call(request):
    """Invariante (Consultor, 2026-10-22): la NONE de la última llamada (LastCall.prepare) NUNCA
    debe sobrescribir un tool_config que el emisor ya fijó a ANY (una llamada FORZADA). Se mira el
    tool_config del propio request, no un flag de reparación, así que preserva CUALQUIER llamada
    forzada a ANY. Hoy el único emisor de ANY es la reparación de formulario (before_model,
    uony_adk_agent.py:195-197, allowed_function_names=['ask_user']); machacarla a NONE dejaría al
    modelo sin poder llamar ask_user y el turno acabaría en form_unavailable."""
    config = getattr(request, 'config', None)
    tool_config = getattr(config, 'tool_config', None)
    fcc = getattr(tool_config, 'function_calling_config', None)
    mode = getattr(fcc, 'mode', None)
    return getattr(mode, 'name', mode) == 'ANY'


class _BoundedGemini(Gemini):
    _usage: dict = PrivateAttr(default_factory=dict)
    _on_attempt: object = PrivateAttr(default=None)
    _on_complete: object = PrivateAttr(default=None)
    _policy: object = PrivateAttr(default=None)
    _ledger: object = PrivateAttr(default=None)
    _last_config: object = PrivateAttr(default=None)
    _live: object = PrivateAttr(default=None)
    _last_ms: int = PrivateAttr(default=0)
    _relay: object = PrivateAttr(default=None)

    def set_usage(self, usage, on_attempt=None, on_complete=None, policy=None, ledger=None,
                  last_config=None, live=None):
        """policy and ledger (hallazgo B): the written agent's retries, with
        every attempt recorded through the ledger before it is sent.
        last_config: prepares the last call (lote 7), for a call asked again here.
        live: what the customer sees while a call writes (F1-S, with a policy only)."""
        self._usage = usage
        self._on_attempt = on_attempt
        self._on_complete = on_complete
        self._policy = policy
        self._ledger = ledger
        self._last_config = last_config
        self._live = live if policy is not None else None

    async def generate_content_async(self, request, stream=False):
        # The budget counts logical calls; a retry belongs to its call (ESPEC-F1 §6.4).
        if stream or self._usage['calls'] >= 3:
            raise CloudError('tool_limit')
        # ADK merges agent/run configs and can drop these SDK-only controls.
        # Set them on the final LlmRequest immediately before the SDK call.
        if request.config is None:
            raise CloudError('invalid_response')
        request.config.automatic_continuation = False
        request.config.automatic_function_calling = types.AutomaticFunctionCallingConfig(
            disable=True)
        if self._relay:  # The rest of a relayed turn stays on the relay model.
            request.model = self._relay
        while True:
            collected = await self._call(request)
            # Gemini occasionally emits an unparseable function call, or (lote
            # 6) a reply with nothing in it. That call is already accounted and
            # logged; ask again within the same three-call budget instead of
            # failing the turn (20-10-2026, spoken Drive turn).
            malformed = str(getattr(collected, 'error_code', None) or '').endswith(
                'MALFORMED_FUNCTION_CALL')
            empty = (not getattr(collected, 'error_code', None)
                     and not collected.get_function_calls() and not visible_text(collected))
            if (malformed or empty) and self._usage['calls'] < 3:
                logger.warning(
                    'ADK agent %s, retrying attempt=%s',
                    'malformed function call' if malformed else 'empty reply',
                    self._usage['attemptedCalls'])
                if (self._usage['calls'] == 2 and self._last_config
                        and not _forces_function_call(request)):
                    self._last_config(request)
                continue
            yield collected
            return

    async def _call(self, request):
        """One logical call. With a policy, one retry of a transient Google
        error that fits the deadline, two after a 429 (lote 6): the same
        request (contents and thought signatures); no tool runs before the
        completion checkpoint. Never again once it showed text (F1-S, D)."""
        ordinal = self._usage['calls'] + 1
        attempt, failures = 1, []
        while True:
            timeout_ms = None
            streamed = bool(self._live and self._live.allowed() and progressive())
            if self._policy:
                timeout_ms = self._policy.attempt_timeout_ms()
                if timeout_ms is None:  # No whole attempt fits: nothing is sent.
                    if not failures:
                        raise CloudError('deadline_exceeded')
                    self._unresolved(*(failure[1] for failure in failures))
                    self._ledger.failed(ordinal, attempt - 1, *failures[-1][1:])
                    raise failures[-1][0]
                request.config.http_options = types.HttpOptions(
                    api_version='v1',
                    timeout=self._policy.remaining_ms() if streamed else timeout_ms,
                    retry_options=types.HttpRetryOptions(attempts=1))
            # The durable record precedes the SDK's HTTP call.
            if self._ledger:
                if attempt == 1:
                    self._ledger.attempt(ordinal, timeout_ms)
                else:
                    self._ledger.retry(ordinal, *failures[-1][1:], timeout_ms, attempt=attempt - 1)
            elif self._on_attempt:
                self._on_attempt(ordinal)
            started = time.monotonic()
            first_chunk = timeout_ms if streamed else None
            relay = (streamed and first_chunk and ordinal == 1 and not self._relay
                     and needs_relay(request.model or self.model))
            if relay:
                first_chunk = min(first_chunk, RELAY_FIRST_CHUNK_MS)
            quick = (streamed and first_chunk and attempt == 1 and not relay
                     and (request.model or self.model) in QUICK_FIRST_CHUNK_MODELS)
            if quick:
                first_chunk = min(first_chunk, QUICK_FIRST_CHUNK_MS)
            try:
                return await self._attempt(request, ordinal, attempt, started, first_chunk)
            except LeaseLost:
                raise
            except Exception as error:
                elapsed = round((time.monotonic() - started) * 1000)
                shown = streamed and self._live.drop()
                kind, code = error_kind(error), http_code(error)
                wait = (backoff_seconds(kind, retry=attempt)
                        if retry_kind(error) and not shown else None)
                if (relay and not shown and isinstance(error, StreamTimeout)
                        and str(error) == 'first_chunk'):
                    self._start_relay(request)
                    wait = 0
                elif (quick and wait is not None and isinstance(error, StreamTimeout)
                        and str(error) == 'first_chunk'):
                    logger.warning('ADK agent quick retry model=%s first_chunk_ms=%d',
                                   request.model or self.model, first_chunk)
                    wait = 0  # Flash atascado: otro intento ya, con el plazo normal.
                elif (wait is not None and not self._relay and not isinstance(error, StreamTimeout)
                        and needs_relay(request.model or self.model)):
                    # 11-12 noche (prueba real «vuelve a Auto»): Carbon devolvió 504 dos veces
                    # en la llamada tras la herramienta. Cualquier fallo pasajero de Gemini 4,
                    # en cualquier llamada del turno, pasa al relevo en vez de repetir.
                    self._start_relay(request, mid_turn=ordinal > 1)
                    wait = 0
                elif (wait is not None and not self._relay and not isinstance(error, StreamTimeout)
                        and (request.model or self.model) in FLASH_RELAY):
                    self._start_relay(request, mid_turn=ordinal > 1,
                                      to=FLASH_RELAY[request.model or self.model])
                    wait = 0
                if (wait is not None and self._policy and
                        attempt <= self._policy.retries_for(kind) and self._policy.fits(wait)
                        and (not self._ledger or self._ledger.retries_left() > 0)):
                    failures.append((error, kind, code, elapsed))
                    await asyncio.sleep(wait)
                    attempt += 1
                    continue
                self._unresolved(kind, *(failure[1] for failure in failures))
                if self._ledger:
                    self._ledger.failed(ordinal, attempt, kind, code, elapsed)
                raise

    def _start_relay(self, request, mid_turn=False, to=RELAY_MODEL):
        """Gemini 4 did not start in time: this call and the rest go to RELAY_MODEL.
        Mid-turn, the history holds Gemini 4's thought signatures: they become the
        signature Google documents for a trace from another model (probado en
        Vertex 11-12: sin firma, 400; con ella, 200)."""
        logger.warning('ADK agent relay from=%s to=%s mid_turn=%s',
                       request.model or self.model, to, mid_turn)
        if mid_turn:
            foreign_signatures(request.contents)
        self._relay = request.model = to
        self._usage['relayModel'] = to  # Read by finish; never persisted (safe_usage).
        if self._ledger is not None and hasattr(self._ledger, 'meta'):
            self._ledger.meta = (to, *self._ledger.meta[1:])

    def _unresolved(self, *kinds):
        """A call that ends failed stays unresolved if an attempt of it may have
        consumed: the request is then unknown. A retry that completes resolves
        its call; the failed attempt still counts in uncertainCalls."""
        if any(kind and kind not in NOT_CONSUMED for kind in kinds):
            self._usage['unresolvedCalls'] = self._usage.get('unresolvedCalls', 0) + 1

    async def _attempt(self, request, ordinal, attempt, started, first_chunk_ms=None):
        self._usage['attemptedCalls'] += 1
        completed = rejected = False
        collected = None
        try:
            if first_chunk_ms:
                collected = await self._streamed(request, ordinal, attempt, first_chunk_ms)
            else:
                async for response in super().generate_content_async(request, stream=False):
                    if collected is not None:
                        raise invalid('multiple_responses')
                    collected = response
            if collected is None:
                raise invalid('no_response')
            reported = getattr(getattr(collected, 'usage_metadata', None),
                               'total_token_count', None)
            if reported is not None and (type(reported) is not int or reported < 0):
                raise invalid('bad_usage')
            completed_usage = {**self._usage, 'calls': ordinal,
                'totalTokenCount': self._usage['totalTokenCount'] + (reported or 0)}
            if self._ledger:
                self._ledger.completed(ordinal, attempt, completed_usage,
                                       round((time.monotonic() - started) * 1000))
            elif self._on_complete:
                self._on_complete(ordinal, completed_usage)
            self._usage.update(completed_usage)
            completed = True
            # Runner cannot inspect the reply or dispatch a tool until the
            # completion checkpoint has committed.
            return collected
        except Exception as error:
            rejected = error_kind(error) in NOT_CONSUMED  # A 429, or a 401/403 with its reason.
            raise
        finally:
            if not completed:
                key = 'rejectedCalls' if rejected else 'uncertainCalls'
                self._usage[key] = self._usage.get(key, 0) + 1
            # ADK-FLUJOS §13: wall clock and observed usage per call, counts
            # only (real voice, 20-10-2026: one call took 2 s, another 33 s).
            meta = getattr(collected, 'usage_metadata', None)
            self._last_ms = round((time.monotonic() - started) * 1000)
            logger.warning('ADK agent model call ordinal=%d attempt=%d model=%s completed=%s '
                'elapsed_ms=%d prompt=%s output=%s thoughts=%s total=%s', ordinal, attempt,
                request.model or self.model, completed, self._last_ms,
                *(getattr(meta, key, None) for key in ('prompt_token_count',
                  'candidates_token_count', 'thoughts_token_count', 'total_token_count')))

    async def _streamed(self, request, ordinal, attempt, first_chunk_ms):
        """One streamed attempt: its text shown as it comes, its aggregate returned."""
        live, final, first = self._live, None, None
        live.start(request)
        loop = asyncio.get_running_loop()
        opened = loop.time()
        total = opened + self._policy.remaining_ms() / 1000
        limit = asyncio.timeout_at(min(total, opened + first_chunk_ms / 1000))
        try:
            async with limit:
                async with aclosing(super().generate_content_async(request, stream=True)) as chunks:
                    async for response in chunks:
                        if first is None:  # Only the total is left once the stream answers.
                            first = round((loop.time() - opened) * 1000)
                            limit.reschedule(total)
                        if response.partial:
                            live.feed(response)
                        elif final is not None:
                            raise invalid('multiple_responses')
                        else:
                            final = response
        except TimeoutError:
            if not limit.expired():
                raise
            raise StreamTimeout('total' if first is not None else 'first_chunk') from None
        finally:
            # Counts only: never the text.
            logger.warning('ADK agent live text ordinal=%d attempt=%d first_chunk_ms=%s '
                           'writes=%d chars=%d', ordinal, attempt, first, live.writes,
                           len(live.shown))
        final = unary(final)
        if final.finish_reason is None and final.error_code is None and visible_text(final):
            # It ended without its last chunk: never an apparently whole answer.
            raise invalid('stream_cut')
        return final
