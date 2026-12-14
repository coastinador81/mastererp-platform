"""Cambiar la IA de Uony desde el chat (decisión del dueño, 11-12-2026).

«Para esta tarea usa el modelo X» o «pásate a calidad alta»: Uony guarda la misma
preferencia que el selector (uony_preferences) y el selector lo muestra al acabar el
turno. Rige desde el siguiente mensaje: el turno actual ya corre con su modelo.
Solo opciones que la cuenta tiene disponibles (uony_models.options/resolve).
"""
from fastapi import HTTPException

from .uony_models import FLASH, LITE, PRO, options, resolve

TOOL_NAME = 'set_ai_model'
QUALITY_IDS = {'auto': 'auto', 'media': FLASH, 'baja': LITE, 'alta': PRO}
DECLARATION = {
    'name': TOOL_NAME,
    'description': (
        'Cambia la IA con la que Uony responde a este cliente, como el selector de la caja de texto. Úsala solo '
        'cuando el cliente lo pida de forma expresa («usa el modelo X», «pásate a calidad alta», «vuelve a Auto»). '
        'choice: auto, alta, media, baja o el id de un modelo de la lista que devuelve (por ejemplo gemini-4-carbon). '
        'Rige desde su siguiente mensaje. Sin choice, solo devuelve las opciones disponibles.'),
    'parameters': {'type': 'OBJECT', 'properties': {
        'choice': {'type': 'STRING', 'description': 'auto, alta, media, baja o el id de un modelo disponible.'}}},
}


class ModelChoiceTools:
    def __init__(self, database, user):
        self.database, self.user = database, user
        self.changed = None  # La preferencia guardada en este turno, para finish y el registro.

    def call(self, args):
        if not isinstance(args, dict) or set(args) - {'choice'}:
            return {'error': 'invalid_tool', 'message': 'Solo recibe choice.'}
        choice = str(args.get('choice') or '').strip().lower()
        with self.database.connect() as c:
            catalog = options(c, self.user)
            available = [{'id': 'auto', 'name': 'Auto (Uony)'}] + [
                {'id': m['id'], 'name': m['label'], 'detail': m['detail']} for m in catalog['models']]
            if not choice:
                return {'options': available, 'current': catalog['preferences']}
            model = QUALITY_IDS.get(choice, choice)
            effort = catalog['preferences'].get('effort') or 'medium'
            try:
                resolve(model, effort, catalog)
            except HTTPException:
                try:
                    effort = 'medium'
                    resolve(model, effort, catalog)
                except HTTPException:
                    return {'error': 'not_available', 'options': available,
                            'message': 'Esa IA no está disponible en esta cuenta. Ofrece una de las opciones.'}
            c.execute('INSERT INTO uony_preferences(user_id,model,effort) VALUES(%s,%s,%s) ON CONFLICT(user_id) '
                      'DO UPDATE SET model=excluded.model,effort=excluded.effort,updated_at=now()',
                      (self.user['id'], model, effort))
        name = next((item['name'] for item in available if item['id'] == model), model)
        self.changed = {'model': model, 'effort': effort}
        return {'saved': True, 'model': model, 'name': name,
                'note': 'Guardado. Se aplica desde su siguiente mensaje y el selector ya lo muestra.'}
