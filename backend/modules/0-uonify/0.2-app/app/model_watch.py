"""Vigilante de modelos de Google: descubre, prueba y cambia solo (decisión del dueño, 10-12-2026).

Una pasada (``ModelWatch.run_once``):

1. Descubre los modelos de Google con la API de modelos de Vertex
   (``v1beta1/publishers/google/models``, todas las versiones) usando la conexión de Google Cloud
   de la cuenta vigilante (la del dueño; ``model-watch.json`` en los secretos del servidor).
2. Lee las fechas de retirada y el sustituto oficial de la página de ciclo de vida de Google
   (ninguna API los da). Si la página no se puede leer, la pasada sigue sin fechas.
3. Prueba de humo de cada modelo NUEVO de una familia conocida: una generación mínima con la
   MISMA forma de petición que usa Uonify. Gasto con tope mensual (5 USD por defecto) en Redis;
   si la prueba no cabe en el tope, espera al mes siguiente.
4. Elige el modelo de cada función (``model_catalog.ALIASES``) y guarda el estado vivo.

Nunca registra tokens, respuestas ni contenido. Sin cuenta vigilante, no hace nada.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from decimal import Decimal
import html
import json
import logging
import re

import requests

from . import model_catalog as catalog
from . import model_naming as naming
from . import model_pricing as pricing
from . import model_tiers as tiers
from .model_watch_probes import Prober, WatchError

logger = logging.getLogger('uonify.model_watch')

MODELS_URL = 'https://aiplatform.googleapis.com/v1beta1/publishers/google/models'
LIFECYCLE_URL = ('https://docs.cloud.google.com/vertex-ai/generative-ai/docs/learn/'
                 'model-versions')
CONFIG_FILE = 'model-watch.json'
DEFAULT_BUDGET_USD = Decimal('5')
SPEND_KEY = 'uonify:model-watch:spend:'
LOCK_KEY = 'uonify:model-watch:lock'
HISTORY_LIMIT = 50
# Con qué petición de producción se prueba un modelo nuevo de cada capacidad.
PROBE_ALIAS = {'chat': 'chat.agente', 'imagen': 'imagen.estandar', 'voz_off': 'voz.narracion',
               'video': 'video.rapido'}



@dataclass
class WatchConfig:
    user_id: str
    budget_usd: Decimal = DEFAULT_BUDGET_USD
    pins: dict = field(default_factory=dict)  # {'chat': {'alta': 'gemini-4-neon'}}

    @classmethod
    def load(cls, secrets_directory: str):
        from pathlib import Path
        path = Path(secrets_directory) / CONFIG_FILE
        if not path.is_file():
            return None
        data = json.loads(path.read_text(encoding='utf-8'))
        user_id = data.get('userId')
        if not isinstance(user_id, str) or not re.fullmatch(r'[0-9a-f-]{36}', user_id):
            raise WatchError('model-watch.json sin userId válido')
        budget = Decimal(str(data.get('monthlyBudgetUsd', DEFAULT_BUDGET_USD)))
        if not Decimal('0') <= budget <= Decimal('50'):
            raise WatchError('monthlyBudgetUsd fuera de 0..50')
        pins = data.get('qualityPins') or {}
        if not isinstance(pins, dict) or not all(
                capability in naming.QUALITY_BASES and isinstance(chosen, dict)
                and all(q in naming.QUALITIES and isinstance(m, str) for q, m in chosen.items())
                for capability, chosen in pins.items()):
            raise WatchError('qualityPins no válido')
        return cls(user_id, budget, pins)


# --------------------------------------------------------------------------- descubrimiento

_STAGE = {'GA': 'ga', 'PUBLIC_PREVIEW': 'preview', 'PRIVATE_PREVIEW': 'preview',
          'EXPERIMENTAL': 'preview', 'DEPRECATED': 'deprecated'}


def parse_discovery(pages) -> dict:
    """{id: launch_stage} solo de familias conocidas, a partir de las páginas de la API."""
    found = {}
    for page in pages:
        for item in (page or {}).get('publisherModels') or ():
            name = item.get('name') if isinstance(item, dict) else None
            if not isinstance(name, str):
                continue
            model = name.rsplit('/', 1)[-1].split('@', 1)[0]
            if catalog.family_of(model) is None and naming.capability_of(model) is None:
                continue
            stage = _STAGE.get(item.get('launchStage'), 'preview')
            # Si una versión es GA y otra preview, manda la GA.
            if found.get(model) != 'ga':
                found[model] = stage
    return found


def discover(token: str, project: str, http=requests) -> dict:
    pages, page_token = [], None
    for _ in range(30):
        params = {'pageSize': 100, 'listAllVersions': 'true'}
        if page_token:
            params['pageToken'] = page_token
        response = http.get(MODELS_URL, params=params, timeout=20, headers={
            'Authorization': 'Bearer ' + token, 'x-goog-user-project': project})
        if response.status_code != 200:
            raise WatchError(f'descubrimiento_http_{response.status_code}')
        data = response.json()
        pages.append(data)
        page_token = data.get('nextPageToken')
        if not page_token:
            return parse_discovery(pages)
    raise WatchError('descubrimiento_demasiadas_paginas')


# El listado de Vertex omite Veo, Lyria y Live: los ids que salen en la página de precios se
# confirman uno a uno (global y, si no, us-central1). Solo lectura de metadatos, sin coste.
CONFIRM_HOSTS = ('https://aiplatform.googleapis.com',
                 'https://us-central1-aiplatform.googleapis.com')
CONFIRM_LIMIT = 40


def confirm(models, token: str, project: str, http=requests) -> dict:
    """{id: launch_stage} de los ids que Google confirma para nuestro proyecto."""
    found = {}
    for model in sorted(models)[:CONFIRM_LIMIT]:
        for host in CONFIRM_HOSTS:
            try:
                response = http.get(f'{host}/v1beta1/publishers/google/models/{model}',
                                    timeout=15, headers={'Authorization': 'Bearer ' + token,
                                                         'x-goog-user-project': project})
            except requests.RequestException:
                continue
            if response.status_code == 200:
                data = response.json() or {}
                found[model] = _STAGE.get(data.get('launchStage'), 'preview')
                break
    return found


# --------------------------------------------------------------------------- ciclo de vida

_DATE = re.compile(r'(January|February|March|April|May|June|July|August|September|October|'
                   r'November|December)\s+(\d{1,2}),\s+(\d{4})')
_MONTHS = {name: index for index, name in enumerate(
    ('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September',
     'October', 'November', 'December'), start=1)}
_MODEL_ID = re.compile(r'\b(?:gemini|veo|lyria|imagen)-[a-z0-9.\-]+[a-z0-9]\b')


def _cells(row_html: str):
    return [' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', cell)).split())
            for cell in re.findall(r'<t[hd][^>]*>(.*?)</t[hd]>', row_html, re.S)]


def parse_lifecycle(page_html: str) -> dict:
    """{id: {'retire_on': 'AAAA-MM-DD', 'replacement': id|None}} de las tablas de la página.

    Toma la columna cuya cabecera habla de retirada; si la fecha dice «or later», es el día MÁS
    TEMPRANO posible y así se usa (Google no la adelanta, solo puede retrasarla)."""
    result = {}
    for table in re.findall(r'<table.*?</table>', page_html or '', re.S):
        rows = re.findall(r'<tr.*?</tr>', table, re.S)
        if not rows:
            continue
        header = [cell.lower() for cell in _cells(rows[0])]
        retire_col = next((i for i, cell in enumerate(header)
                           if 'retire' in cell or 'discontinu' in cell), None)
        replace_col = next((i for i, cell in enumerate(header)
                            if 'replacement' in cell or 'upgrade' in cell
                            or 'recommended' in cell), None)
        release_col = next((i for i, cell in enumerate(header) if 'release' in cell), None)
        if retire_col is None:
            continue
        for row in rows[1:]:
            cells = _cells(row)
            if len(cells) <= retire_col or not cells:
                continue
            ids = _MODEL_ID.findall(cells[0])
            if not ids:
                continue
            match = _DATE.search(cells[retire_col])
            if not match:
                continue
            month, day, year = _MONTHS[match.group(1)], int(match.group(2)), int(match.group(3))
            replacement = None
            if replace_col is not None and len(cells) > replace_col:
                found = _MODEL_ID.findall(cells[replace_col])
                replacement = found[0] if found else None
            released = None
            if release_col is not None and len(cells) > release_col:
                found_date = _DATE.search(cells[release_col])
                if found_date:
                    released = date(int(found_date.group(3)), _MONTHS[found_date.group(1)],
                                    int(found_date.group(2))).isoformat()
            for model in ids:
                if catalog.family_of(model) is not None or naming.capability_of(model):
                    result[model] = {'retire_on': date(year, month, day).isoformat(),
                                     'replacement': replacement}
                    if released:
                        result[model]['released'] = released
    return result


def lifecycle(http=requests) -> dict:
    try:
        response = http.get(LIFECYCLE_URL, timeout=20)
        if response.status_code != 200:
            logger.warning('model_watch_lifecycle_http status=%s', response.status_code)
            return {}
        return parse_lifecycle(response.text)
    except requests.RequestException as error:
        logger.warning('model_watch_lifecycle_failed error_class=%s', type(error).__name__)
        return {}


# --------------------------------------------------------------------------- decisión

def _version(model):
    family = catalog.family_of(model)
    return family.version(model) if family else ()


def base_ok(alias: catalog.Alias, state: dict, today: date) -> bool:
    info = (state.get('models') or {}).get(alias.base) or {}
    return not info.get('missing_since') and not catalog._retire_soon(info, today)


def choose(alias: catalog.Alias, state: dict, today: date) -> tuple[str, str]:
    """(modelo, motivo) para una función. Nunca deja una función sin modelo."""
    current = (state.get('aliases') or {}).get(alias.name) or alias.base
    candidates = [model for model in (state.get('models') or {})
                  if model != alias.base and catalog.usable(model, alias, state, today)]
    if base_ok(alias, state, today):
        candidates.append(alias.base)
    current_ok = current in candidates
    # Sin alternativa, nunca se queda en un modelo que ya no está: vuelve a la base.
    fallback = current if (current == alias.base or catalog.usable(
        current, alias, {**state, 'models': {**(state.get('models') or {}), current: {
            **((state.get('models') or {}).get(current) or {}), 'retire_on': None}}}, today)
        ) else alias.base
    if alias.name in catalog.NEWEST_ALIASES:
        if candidates:
            best = max(candidates, key=_version)
            return best, ('nuevo' if best != current else 'igual')
        return fallback, 'sin_alternativa'
    if current_ok:
        return current, 'igual'
    if candidates:
        # Preferir el sustituto oficial de Google si está listo.
        info = (state.get('models') or {}).get(current) or {}
        official = info.get('replacement')
        if official in candidates:
            return official, 'retirada'
        return max(candidates, key=_version), 'retirada'
    return fallback, 'sin_alternativa'


def merge(previous: dict, discovered: dict, life: dict, now: datetime) -> dict:
    """Une lo que ya se sabía con lo descubierto hoy. Un modelo que deja de aparecer se marca;
    si el listado vino muy corto (respuesta parcial), no se marca nada."""
    models = {model: dict(info) for model, info in (previous.get('models') or {}).items()
              if isinstance(info, dict)}
    stamp = now.isoformat(timespec='seconds')
    known_live = [model for model, info in models.items() if info.get('seen_at')]
    partial = bool(known_live) and len([m for m in known_live if m in discovered]) < len(known_live) / 2
    for model, stage in discovered.items():
        info = models.setdefault(model, {'smoke': 'pending', 'first_seen': stamp})
        info['launch_stage'] = stage
        info['seen_at'] = stamp
        if info.get('smoke') == 'older':  # Estado antiguo: ahora una calidad puede pedirlo.
            info['smoke'] = 'pending'
        info.pop('missing_since', None)
    if not partial:
        for model, info in models.items():
            if model not in discovered and info.get('seen_at') and not info.get('missing_since'):
                info['missing_since'] = stamp
    for model, data in life.items():
        if model in models:
            models[model].update(data)
    # Los ids base se conocen aunque Google no los liste hoy (no requieren prueba).
    for alias in catalog.ALIASES.values():
        info = models.setdefault(alias.base, {'first_seen': stamp})
        info['smoke'] = 'base'
        if alias.base in life:
            info.update(life[alias.base])
    return {'schema': catalog.STATE_SCHEMA, 'models': models,
            'aliases': dict(previous.get('aliases') or {}),
            'history': list(previous.get('history') or ())[-HISTORY_LIMIT:],
            'updated_at': stamp}


# --------------------------------------------------------------------------- pasada

@dataclass
class RunReport:
    discovered: int = 0
    probed: list = field(default_factory=list)
    changes: list = field(default_factory=list)
    skipped_budget: list = field(default_factory=list)


class ModelWatch:
    def __init__(self, settings, database, cloud=None, *, store=None, prober=None,
                 http=requests, clock=None):
        from .google_cloud_provider import GoogleCloudProvider
        self.settings = settings
        self.database = database
        self.cloud = cloud or GoogleCloudProvider(settings)
        self.store = store or catalog.STORE
        self.prober = prober or Prober(http)
        self.http = http
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.stage = 'inicio'
        self._token = self._project = None

    # ---- credencial de la cuenta vigilante
    def credential(self, config: WatchConfig):
        from cryptography.fernet import Fernet
        with self.database.connect() as connection:
            cloud = connection.execute(
                'SELECT status,project_id,refresh_encrypted,project_check FROM '
                'google_cloud_connections WHERE user_id=%s', (config.user_id,)).fetchone()
        if (not cloud or cloud['status'] != 'connected'
                or not (cloud['project_check'] or {}).get('ready')):
            raise WatchError('cuenta_vigilante_sin_google_cloud')
        refresh = Fernet(self.settings.encryption_key).decrypt(
            cloud['refresh_encrypted'].encode()).decode()
        return self.cloud.refresh(refresh), cloud['project_id']

    # ---- tope de gasto
    def _spend_key(self, now):
        return SPEND_KEY + now.strftime('%Y-%m')

    def spent(self, now) -> Decimal:
        client = self.store._redis()
        raw = client.get(self._spend_key(now)) if client is not None else None
        try:
            return Decimal(raw or '0')
        except ArithmeticError:
            return Decimal('0')

    def charge(self, now, amount: Decimal) -> None:
        client = self.store._redis()
        if client is None:
            raise WatchError('sin_redis_para_el_tope')
        key = self._spend_key(now)
        client.incrbyfloat(key, float(amount))
        client.expire(key, 40 * 24 * 60 * 60)

    # ---- prueba de humo de un modelo (con tope de gasto)
    def _probe(self, state, report, alias, model, now, config) -> None:
        info = state['models'][model]
        cost = self.prober.cost(alias)
        if self.spent(now) + cost > config.budget_usd:
            report.skipped_budget.append(model)
            return
        self.charge(now, cost)
        try:
            passed = bool(self.prober.probe(alias, model, token=self._token,
                                            project=self._project))
        except Exception as error:  # Nunca se registra el mensaje: puede llevar datos.
            logger.warning('model_watch_probe_error model=%s error_class=%s',
                           model, type(error).__name__)
            passed = False
        info['smoke'] = 'passed' if passed else ('retry' if info.get('smoke') == 'pending'
                                                 else 'failed')
        info['smoke_at'] = now.isoformat(timespec='seconds')
        report.probed.append((model, info['smoke']))

    # ---- pasada completa
    def run_once(self, config: WatchConfig) -> RunReport:
        now = self.clock()
        today = now.date()
        report = RunReport()
        self.stage = 'credencial'
        self._token, self._project = self.credential(config)
        self.stage = 'descubrimiento'
        discovered = discover(self._token, self._project, self.http)
        self.stage = 'precios'
        prices = pricing.fetch_prices(today, self.http)
        hidden = [model for model in prices if model not in discovered
                  and naming.capability_of(model) in ('video', 'musica')]
        if hidden:
            discovered.update(confirm(hidden, self._token, self._project, self.http))
        report.discovered = len(discovered)
        self.stage = 'ciclo_de_vida'
        previous = self.store.state() or {}
        state = merge(previous, discovered, lifecycle(self.http), now)
        state['prices'] = ({model: price for model, price in prices.items()
                            if model in state['models']}
                           if prices else dict(previous.get('prices') or {}))

        # Prueba de humo de las funciones de siempre: modelos nuevos de su familia.
        self.stage = 'pruebas'
        pending = []
        for model, info in state['models'].items():
            if info.get('smoke') not in ('pending', 'retry') or info.get('missing_since'):
                continue
            alias_name = catalog.alias_for_model(model)
            if alias_name is None:
                continue
            alias = catalog.ALIASES[alias_name]
            if alias.ga_only and info.get('launch_stage') != 'ga':
                continue  # Se probará cuando pase a GA (o si una calidad lo necesita).
            if _version(model) <= _version(alias.base):
                continue  # Más viejo que la base: solo se prueba si una calidad lo pide.
            if not self.prober.can_probe(alias):
                info['smoke'] = 'unprobed'
                continue
            pending.append((alias, model))
        pending.sort(key=lambda item: _version(item[1]), reverse=True)
        for alias, model in pending:
            self._probe(state, report, alias, model, now, config)

        # Calidades: solo se prueban los modelos que ocuparían una calidad si pasaran.
        self.stage = 'calidades'
        tried = {model for model, _ in report.probed}
        for _ in range(3):
            hypothesis = {**state, 'models': {
                model: ({**info, 'smoke': 'passed'}
                        if info.get('smoke') in ('pending', 'retry') and model not in tried
                        else info) for model, info in state['models'].items()}}
            wanted = sorted({model for capability, chosen in tiers.compute(
                hypothesis, today, config.pins).items() for quality, model in chosen.items()
                if quality in naming.QUALITIES and model not in tried
                and state['models'].get(model, {}).get('smoke') in ('pending', 'retry')})
            if not wanted:
                break
            for model in wanted:
                tried.add(model)
                alias = PROBE_ALIAS.get(naming.capability_of(model))
                if alias is None or not self.prober.can_probe(catalog.ALIASES[alias]):
                    state['models'][model]['smoke'] = 'unprobed'
                    continue
                self._probe(state, report, catalog.ALIASES[alias], model, now, config)
        previous_tiers = previous.get('tiers') or {}
        state['tiers'] = tiers.compute(state, today, config.pins)
        for capability, chosen in state['tiers'].items():
            for quality in naming.QUALITIES:
                before = (previous_tiers.get(capability) or {}).get(quality)
                if before is not None and before != chosen[quality]:
                    change = {'at': state['updated_at'], 'alias': f'{capability}.{quality}',
                              'from': before, 'to': chosen[quality], 'reason': 'calidad'}
                    state['history'].append(change)
                    report.changes.append(change)
                    logger.warning('model_quality_changed capability=%s quality=%s from=%s to=%s',
                                   capability, quality, before, chosen[quality])

        self.stage = 'guardar'
        for alias in catalog.ALIASES.values():
            previous = state['aliases'].get(alias.name) or alias.base
            chosen, reason = choose(alias, state, today)
            state['aliases'][alias.name] = chosen
            if chosen != previous:
                change = {'at': state['updated_at'], 'alias': alias.name, 'from': previous,
                          'to': chosen, 'reason': reason}
                state['history'].append(change)
                report.changes.append(change)
                logger.warning('model_catalog_changed alias=%s from=%s to=%s reason=%s',
                               alias.name, previous, chosen, reason)
            elif reason == 'sin_alternativa':
                logger.warning('model_catalog_no_alternative alias=%s model=%s',
                               alias.name, chosen)
        state['history'] = state['history'][-HISTORY_LIMIT:]
        self.store.write(state)
        return report
