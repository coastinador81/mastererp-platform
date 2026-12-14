"""Paso a activo del proyecto en preparación («Preparar este proyecto», H2, dueño 07-12-2026).

El proyecto ACTIVO es la fila de google_cloud_connections: es el único que leen el chat, la voz y el
Estudio. El proyecto EN PREPARACIÓN es la operación de google_setup_operations y lleva sus propias
comprobaciones en google_setup_operations.project_check (migración 151). Mientras se prepara, nada
escribe el proyecto ni las comprobaciones de la conexión, así que si la preparación falla o se
abandona, Uony sigue en el proyecto anterior.

activate() es el único sitio que cambia el proyecto activo, y solo lo llaman dos caminos:
1. check_model, en la transición fresca a model_test='passed': la prueba de IA acaba de pasar y se
   activa en la misma transacción que escribe uony_model_checks.
2. prepare(), cuando el cliente eligió a propósito un proyecto que ya estaba preparado: creó una
   operación para él y esa operación llega a 'passed' en esta petición reutilizando la prueba ya
   hecha, sin otra prueba de pago.
Nunca activan: la relectura de una operación que ya estaba en 'passed' (mismo requestId), la
revisión (diagnostics), la consulta o elección de proyecto (PUT /project) ni ningún GET.

Antes de activar se vuelve a comprobar, con el candado de preparación del cliente y la conexión
bloqueada (FOR UPDATE de credentials()), que la operación sigue siendo la selección vigente: la
última que creó. Si eligió otro proyecto después, esta operación queda preparada pero no se activa.
Activar exige además «Listo»: comprobaciones del proyecto en verde y su fila en uony_model_checks.
"""
from psycopg.types.json import Jsonb
from .uony_models import FLASH


def current_operation(connection, user):
    """Selección vigente del cliente: la última preparación que creó con esta cuenta de Google."""
    return connection.execute('''SELECT * FROM google_setup_operations WHERE user_id=%s
        AND google_subject=%s ORDER BY created_at DESC LIMIT 1''',(user['id'],user['google_subject'])).fetchone()


def activate(connection, user, operation):
    current = current_operation(connection,user)
    if not current or current['id'] != operation['id'] or operation['model_test'] != 'passed':
        return False
    check = operation.get('project_check') or {}
    tested = connection.execute('''SELECT 1 FROM uony_model_checks WHERE user_id=%s AND project_id=%s
        AND google_subject=%s AND model=%s AND effort='medium' ''',
        (user['id'],operation['project_id'],user['google_subject'],FLASH)).fetchone()
    if not check.get('ready') or not tested:
        return False
    return bool(connection.execute('''UPDATE google_cloud_connections SET project_id=%s,project_name=%s,
        project_check=%s,checked_at=now() WHERE user_id=%s AND google_subject=%s RETURNING user_id''',
        (operation['project_id'],operation['project_name'],Jsonb(check),user['id'],user['google_subject'])).fetchone())
