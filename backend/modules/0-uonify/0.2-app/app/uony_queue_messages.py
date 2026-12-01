"""Textos que lee el cliente cuando una petición acaba sin respuesta (capa 2) y el error HTTP de la cola.

Salieron de uony_conversation_queue.py el 01-12-2026 (regla de 500 líneas), sin cambios; se siguen importando
desde allí.
"""
from fastapi import HTTPException

CAPACITY_MESSAGE='Uony está atendiendo muchas peticiones. No hemos enviado tu mensaje. Vuelve a intentarlo en unos instantes.'
# Capa 2 («Consultor google», 21-10-2026; fixed texts in the owner's approval
# list): what the customer reads when a request ends without an answer. Never
# the provider, its quotas or capacity, nor a code; a cause the customer can
# fix names its concrete step and shows this conversation's connection card.
RETRY_LATER='No he podido terminar esto ahora mismo. ¿Lo intento de nuevo?'
UNCONFIRMED_MESSAGE=('No he podido confirmar si esta petición llegó a completarse. No la repetiré '
    'por mi cuenta; revisa el historial antes de pedirla otra vez.')
CANCELLED_MESSAGE='Esta petición se canceló antes de empezar.'
AGENT_LIMIT_MESSAGES={
    'tool_limit':'No he podido terminar en los pasos disponibles. ¿Lo intento por partes?',
    'deadline_exceeded':RETRY_LATER}
FAILURE_MESSAGES={'restore_reconciliation_required':'Esta petición procede de una copia restaurada. Conservamos el encargo, pero debemos verificar si ya se ejecutó antes de volver a intentarlo.',
    'consumption_unknown':UNCONFIRMED_MESSAGE,
    'cancelled':CANCELLED_MESSAGE,
    'reauthorize':'Para seguir, vuelve a autorizar la conexión de tu proyecto desde la tarjeta de esta conversación.',
    'permission_denied':'Para seguir, revisa los permisos y la facturación de tu proyecto desde la tarjeta de esta conversación.',
    'drive_reconnect':'Para seguir, vuelve a conectar tu Drive desde la tarjeta de esta conversación.',
    'erp_reconnect':'Para seguir, conecta tu ERP desde la tarjeta de esta conversación.',
    'erp_changed':'La conexión de tu ERP cambió mientras respondía; esta petición no se completó con otra cuenta o empresa.',
    'google_required':'Conecta tu cuenta y proyecto de Google para hablar con Uony.',
    'quota_exceeded':RETRY_LATER,
    'google_unavailable':RETRY_LATER,
    'access_required':'Tu acceso a Uonify cambió antes de completar esta petición.',
    'product_conflict':'La ficha cambió antes de completar esta petición. Revisa la versión actual.',
    'product_memory_conflict':'La ficha vinculada cambió antes de completar esta petición.',
    'assignment_focus_required':'Actualiza el encargo seleccionado antes de enviar este mensaje.',
    'assignment_focus_conflict':'El encargo seleccionado cambió. Revisa cuál quieres continuar; no se repetirá esta petición automáticamente.',
    'google_changed':'La cuenta o proyecto de Google cambió; esta petición no se envió con otra identidad.',
    'model_changed':'El modelo verificado cambió antes de ejecutar esta petición.',
    'engine_unavailable':'Esta petición no se ha enviado. Vuelve a intentarlo en un momento.',
    **AGENT_LIMIT_MESSAGES,
    'internal_error':'Uony tuvo un fallo interno y no terminó esta petición. Tu conversación se conserva y no se repetirá automáticamente.',
    'semantic_timeout':'La recuperación agotó su tiempo de interpretación. No he iniciado otra ejecución; el intento y su consumo se conservan.',
    # Drive refusals that are not a lost connection (audit F0.5).
    'rate_limited':'Tu Drive está limitando las consultas en este momento. Vuelve a pedírmelo en unos segundos.',
    'file_forbidden':'No tengo permiso para abrir ese archivo de Drive: su propietario o tu organización lo limitan.',
    'file_too_large':'El documento es demasiado grande para leerlo en línea.'}
# A refusal the customer can fix, by the reason the 401/403 gave (D8, mapped
# in google_setup_diagnostics): its own step instead of the general one.
FIXABLE_MESSAGES={
    'billing_required':'Para seguir, activa la facturación de tu proyecto. Te dejo aquí la tarjeta de conexión.',
    'service_disabled':'Para seguir, activa la API de IA en tu proyecto. Te dejo aquí la tarjeta de conexión.',
    'reauthorize':FAILURE_MESSAGES['reauthorize']}
UNCONFIRMED_ACCESS=' Revisa la conexión y los permisos de tu proyecto desde la tarjeta de esta conversación antes de pedir otro intento.'
UNCONFIRMED_RETRY='No he podido confirmar si tu petición anterior se completó. Para repetirla, confirma el reintento.'


def failure_message(code, provider_code=None):
    """The customer's text for a request that ended without an answer."""
    if code in ('reauthorize','permission_denied') and provider_code in FIXABLE_MESSAGES:
        return FIXABLE_MESSAGES[provider_code]  # D8: the step the refusal named.
    return FAILURE_MESSAGES.get(code, RETRY_LATER)


def failure_card(code, provider_code=None):
    """This conversation's connection card for a cause the customer can fix."""
    if code in ('reauthorize','permission_denied','google_required') or provider_code in ('reauthorize','permission_denied'):
        return [{'provider':'cloud','action':'manage'}]
    if code=='drive_reconnect':  # A lost Drive connection: Drive's card, not Cloud's.
        return [{'provider':'drive','action':'manage'}]
    if code=='erp_reconnect':  # ERP · Finanzas sin conexión válida: su tarjeta.
        return [{'provider':'erp','action':'manage'}]
    return None


def error(code, message, status=409):
    return HTTPException(status, detail={'error': code, 'message': message})
