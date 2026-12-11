"""Configuración local: los secretos se leen en el servidor y nunca se devuelven."""
from dataclasses import dataclass
from pathlib import Path
import logging
import json
import os
from urllib.parse import urlsplit
from uuid import UUID
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .uony_semantic_model import SemanticModelPilot


@dataclass(frozen=True, repr=False)
class Settings:
    origin: str
    database: dict
    encryption_key: bytes
    storefront_api_url: str = ''
    google_client_id: str = ''
    google_client_secret: str = ''
    secrets_directory: str = '/run/uonify'
    # Sesión deslizante, como en las apps de consumo: caduca tras 30 días SIN volver
    # (cada visita la renueva) y, como tope absoluto, al año de iniciarse.
    session_seconds: int = 30 * 24 * 60 * 60
    session_max_seconds: int = 365 * 24 * 60 * 60
    # Staged rollout. The public Google button and session contract stay the same.
    login_provider: str = 'google'
    # Kept off until provider parity and an approved chat presentation are verified.
    streaming_enabled: bool = False
    # Staged ADK coordinator. A job keeps its chosen engine even after restart.
    adk_enabled: bool = False
    # A separate local pilot file permits only these account IDs to select ADK.
    # The full enablement above remains a test-only injection, never an env flag.
    adk_pilot_user_ids: tuple[str, ...] = ()
    # Materials pilot is account-scoped and inert without an ADK analyzer.
    # Its separate local allowlist never enables the conversation ADK pilot.
    material_adk_pilot_user_ids: tuple[str, ...] = ()
    # Local Live bridge pilot: no environment switch and no provider by default.
    live_pilot_user_ids: tuple[str, ...] = ()
    # A real Live pilot file must explicitly cap paid admissions per account.
    # The count survives chat erasure and API restarts in a separate ledger.
    live_pilot_session_limit: int | None = None
    # ADK-FLUJOS §11: explicit server-side route per Live pilot account. Listed
    # accounts converse through ADK Runner.run_live; the rest keep the raw route.
    live_adk_user_ids: tuple[str, ...] = ()
    # PIEZA 1 de la voz: cuentas que conversan por el gateway nuevo (client.aio.live.connect).
    # Subconjunto del piloto Live; vacío = nadie usa el gateway (sigue el raw/ADK).
    live_gateway_user_ids: tuple[str, ...] = ()
    # Conservative local admission guard, not a measured production capacity.
    conversation_active_limit: int = 256
    # Opt-in QA budget; requires both an ADK pilot account and workspace project.
    test_daily_request_limit: int = 50
    test_project_ids: tuple[str, ...] = ()
    test_limit_any_project: bool = False
    # Fixed semantic-only qualification; no file means no routing override.
    semantic_model_pilot: 'SemanticModelPilot | None' = None
    # Plan B (lote 6, «Consultor google»): a second semantic opinion before a
    # written read. Off unless UONIFY_READ_INTENT_CHECK=1.
    read_intent_check: bool = False
    # §6 release creativo: allowlist de buckets de SALIDA durable de Veo (y la MISMA que
    # usa el cableado craft de ArtCraft para H15 §3). De config del servidor, nunca del
    # request. Vacía por defecto → el gate falla cerrado hasta que el release la fije.
    creative_output_buckets: tuple[str, ...] = ()
    # §6/H15 §3 (Opción A, aprobada por el Consultor): región donde se autoriza la SALIDA
    # durable. La adopción craft (rewrite GCS) la compara contra metadata.location del
    # bucket; NO es un endpoint Vertex, así que NUNCA 'global'. Verbatim (sin forzar
    # mayúsculas): una región equivocada debe fallar cerrado contra la metadata del bucket,
    # no corregirse en silencio. '' por defecto → fail-closed hasta que el release la fije.
    creative_output_location: str = ''
    # Allowlists de rollout del motor creativo (clips-only): claim (coordinator:564) + dispatch
    # (coordinator:729), leídas vía getattr(settings, …, ()). Vacías por defecto → el coordinador
    # permanece DESACTIVADO por ausencia (fail-closed); se pueblan en el go-live con el id del dueño.
    creative_execution_pilot_user_ids: tuple[str, ...] = ()
    creative_provider_dispatch_pilot_user_ids: tuple[str, ...] = ()
    # Candado c2 (REA): allowlist por-usuario de la ruta de subida clips-only; fail-closed por ausencia.
    creative_upload_pilot_user_ids: tuple[str, ...] = ()
    # Amazon Vendor (149): cuentas que pueden conectar y leer Vendor hasta la revisión de
    # ciberseguridad; sin amazon-vendor-pilot-users.json, nadie (fail-closed por ausencia).
    amazon_vendor_pilot_user_ids: tuple[str, ...] = ()
    # S4: las tarifas del clip ya no son configuración. Salen de la tabla de precios en código
    # (creative_price_table); el fichero de operador creative-clips-only-rate-snapshots.json no se lee.
    # Login simple de admin (correo+contraseña) SOLO local/desarrollo, detrás de flag; por defecto 2FA (prod).
    admin_dev_simple_login: bool = False
    admin_email_transport: str = 'mailpit'
    admin_email_from: str = 'Uonify <acceso@uonify.test>'
    admin_email_region: str = ''
    admin_email_access_key_file: str = ''
    admin_email_secret_key_file: str = ''

    @property
    def callback(self):
        return self.origin + '/api/auth/google/callback'

    @property
    def return_url(self):
        return self.origin + '/?auth=return'

    @property
    def one_tap_origins(self):
        # Orígenes desde los que se acepta Google One Tap: la propia app y, en ai-dev, la web pública.
        public = ('https://uonify.com', 'https://www.uonify.com', 'https://dev.uonify.com')
        return (self.origin,) + (public if self.origin == 'https://ai-dev.uonify.com' else ())

    @property
    def google_ready(self):
        return self.login_provider == 'cognito_google' or bool(self.google_client_id and self.google_client_secret)


def load_settings():
    directory = Path(os.environ.get('UONIFY_SECRETS_DIR', '/run/uonify'))
    provider_file = directory / 'login-provider'
    configured_provider = provider_file.read_text().strip() if provider_file.exists() else 'google'
    login_provider = os.environ.get('UONIFY_LOGIN_PROVIDER', configured_provider)
    if login_provider not in ('google', 'cognito_google'):
        raise RuntimeError('UONIFY_LOGIN_PROVIDER no válido')
    client = json.loads((directory / 'google-oauth.json').read_text()).get('web', {})
    origin = os.environ.get('UONIFY_ORIGIN', 'http://127.0.0.1:5173').rstrip('/')
    storefront_api_url = os.environ.get('UONIFY_STOREFRONT_API_URL', '').rstrip('/')
    if storefront_api_url and storefront_api_url != 'https://btqqku792c.execute-api.us-west-1.amazonaws.com':
        raise RuntimeError('UONIFY_STOREFRONT_API_URL no permitido')
    # Orígenes permitidos de forma explícita: el local y DEV (D-DEV-HOSTING-20261107).
    # ai-dev.uonify.com es el dominio de la app de DEV desde el 09-12-2026; dev.uonify.com
    # se mantiene mientras dura el paso y pasará a servir la web pública.
    # Producción necesita otra configuración.
    if origin not in ('http://127.0.0.1:5173', 'https://dev.uonify.com', 'https://ai-dev.uonify.com'):
        raise RuntimeError('Origen no permitido')
    email_transport = os.environ.get('UONIFY_ADMIN_EMAIL_TRANSPORT', 'mailpit').strip().lower()
    email_from = os.environ.get('UONIFY_ADMIN_EMAIL_FROM', 'Uonify <acceso@uonify.test>').strip()
    email_region = os.environ.get('UONIFY_ADMIN_EMAIL_REGION', '').strip()
    if email_transport not in ('mailpit', 'ses'):
        raise RuntimeError('UONIFY_ADMIN_EMAIL_TRANSPORT no permitido')
    if email_transport == 'ses' and (email_from != 'Uonify <acceso-dev@uonify.com>'
                                     or email_region != 'eu-west-1'):
        raise RuntimeError('El correo SES de DEV necesita remitente y región autorizados')
    try:
        active_limit = int(os.environ.get('UONIFY_CONVERSATION_ACTIVE_LIMIT', '256'))
    except ValueError as exc:
        raise RuntimeError('UONIFY_CONVERSATION_ACTIVE_LIMIT debe ser un entero positivo') from exc
    if active_limit < 1:
        raise RuntimeError('UONIFY_CONVERSATION_ACTIVE_LIMIT debe ser un entero positivo')
    try:
        test_limit = int(os.environ.get('UONIFY_TEST_DAILY_REQUEST_LIMIT', '50'))
        if not 50 <= test_limit <= 200:
            raise ValueError('out of range')
        project_text = os.environ.get('UONIFY_TEST_PROJECT_IDS', '').strip()
        test_projects = tuple(str(UUID(value.strip())) for value in project_text.split(',')) if project_text else ()
        if len(test_projects) != len(set(test_projects)):
            raise ValueError('duplicate projects')
        any_project = os.environ.get('UONIFY_TEST_LIMIT_ANY_PROJECT', '0').strip()
        if any_project not in ('0', '1'):
            raise ValueError('any project flag')
    except (ValueError, TypeError) as exc:
        raise RuntimeError('El presupuesto de prueba necesita un límite entre 50 y 200 y proyectos UUID únicos.') from exc
    def pilot_users(name, *, live=False):
        pilot_file = directory / name
        if not pilot_file.exists():
            return ((), None) if live else ()
        try:
            if pilot_file.stat().st_size > 4096:
                raise ValueError('pilot configuration too large')
            data = json.loads(pilot_file.read_text())
            users = data['userIds']
            expected = {'userIds', 'sessionLimit'} if live else {'userIds'}
            if not isinstance(data, dict) or set(data) != expected or not isinstance(users, list):
                raise ValueError('invalid pilot configuration')
            pilot_user_ids = tuple(str(UUID(value)) for value in users
                                   if isinstance(value, str))
            if len(pilot_user_ids) != len(users) or len(set(pilot_user_ids)) != len(users):
                raise ValueError('invalid pilot users')
            if live:
                limit = data['sessionLimit']
                # Tope de gasto aprobado por el dueño (20-10-2026): hasta 200 sesiones.
                if type(limit) is not int or not 1 <= limit <= 200:
                    raise ValueError('invalid Live pilot session limit')
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
            raise RuntimeError(f'La lista local del piloto {name} no es válida') from exc
        return (pilot_user_ids, limit) if live else pilot_user_ids
    pilot_user_ids = pilot_users('adk-pilot-users.json')
    material_pilot_user_ids = pilot_users('material-adk-pilot-users.json')
    live_pilot_user_ids, live_pilot_session_limit = pilot_users('live-pilot-users.json', live=True)
    live_adk_user_ids = tuple(user for user in pilot_users('live-adk-users.json')
                              if user in live_pilot_user_ids)
    live_gateway_user_ids = tuple(user for user in pilot_users('live-gateway-users.json')
                                  if user in live_pilot_user_ids)
    creative_execution_pilot_user_ids = pilot_users('creative-execution-pilot-users.json')
    creative_provider_dispatch_pilot_user_ids = pilot_users('creative-provider-dispatch-pilot-users.json')
    creative_upload_pilot_user_ids = pilot_users('creative-upload-pilot-users.json')
    try:
        amazon_vendor_pilot_user_ids = pilot_users('amazon-vendor-pilot-users.json')
    except RuntimeError:
        # Vendor (AMZ-11): una lista mal escrita deja el piloto vacío (nadie) y avisa, sin tumbar la API,
        # los workers ni el gateway que comparte con Seller. El aviso no copia nada del fichero.
        logging.getLogger(__name__).warning(
            'La lista local del piloto amazon-vendor-pilot-users.json no es válida: Vendor queda cerrado para todos.')
        amazon_vendor_pilot_user_ids = ()
    from .uony_semantic_model import load_semantic_model_pilot
    semantic_pilot = load_semantic_model_pilot(directory, pilot_user_ids, test_projects)
    return Settings(
        login_provider=login_provider,
        origin=origin,
        secrets_directory=str(directory),
        database={'host': os.environ.get('PGHOST', 'db'), 'dbname': 'uonify',
                  'user': 'uonify', 'password': (directory / 'postgres-password').read_text().strip()},
        encryption_key=(directory / 'encryption-key').read_bytes().strip(),
        storefront_api_url=storefront_api_url,
        google_client_id=client.get('client_id', ''),
        google_client_secret=client.get('client_secret', ''),
        conversation_active_limit=active_limit,
        test_daily_request_limit=test_limit,
        test_project_ids=test_projects,
        test_limit_any_project=any_project == '1',
        adk_pilot_user_ids=pilot_user_ids,
        material_adk_pilot_user_ids=material_pilot_user_ids,
        live_pilot_user_ids=live_pilot_user_ids,
        live_pilot_session_limit=live_pilot_session_limit,
        live_adk_user_ids=live_adk_user_ids,
        live_gateway_user_ids=live_gateway_user_ids,
        semantic_model_pilot=semantic_pilot,
        read_intent_check=os.environ.get('UONIFY_READ_INTENT_CHECK', '') == '1',
        creative_output_buckets=tuple(
            value.strip() for value
            in os.environ.get('UONIFY_CREATIVE_OUTPUT_BUCKETS', '').split(',')
            if value.strip()),
        creative_output_location=os.environ.get(
            'UONIFY_CREATIVE_OUTPUT_LOCATION', '').strip(),
        creative_execution_pilot_user_ids=creative_execution_pilot_user_ids,
        creative_provider_dispatch_pilot_user_ids=creative_provider_dispatch_pilot_user_ids,
        creative_upload_pilot_user_ids=creative_upload_pilot_user_ids,
        amazon_vendor_pilot_user_ids=amazon_vendor_pilot_user_ids,
        admin_dev_simple_login=(os.environ.get('UONIFY_ADMIN_DEV_SIMPLE_LOGIN', '') == '1'
                                and urlsplit(origin).scheme == 'http'
                                and urlsplit(origin).hostname in ('127.0.0.1', 'localhost', '::1')),
        admin_email_transport=email_transport,
        admin_email_from=email_from,
        admin_email_region=email_region,
        admin_email_access_key_file=str(directory / 'ses-access-key-id'),
        admin_email_secret_key_file=str(directory / 'ses-secret-access-key'),
    )
