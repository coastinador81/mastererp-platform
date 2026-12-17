"""Uony usa las skills (17-12-2026): las ve en su instrucción y las carga con use_skill; el cliente pide las suyas con «/nombre».

Solo lectura: devolver unas instrucciones no prepara ni ejecuta nada. Las herramientas y permisos de Uony no
cambian con una skill; cada herramienta sigue con sus propias reglas, tarjetas y precios.
"""
from __future__ import annotations

from .uony_skills import TOOL_NAME, enabled_with_body, slash_name, thread_active

DECLARATION = {
    'name': TOOL_NAME,
    'description': (
        'Carga las instrucciones completas de una de las skills disponibles del cliente (la lista va en tu '
        'instrucción, en «Skills disponibles»). Llámala antes de empezar una tarea a la que encaje una skill y '
        'sigue sus instrucciones con tus herramientas de siempre. Solo lee: no prepara ni gasta nada.'),
    'parameters': {'type': 'OBJECT', 'properties': {
        'name': {'type': 'STRING', 'description': 'El nombre exacto de la skill, por ejemplo video-cine.'}},
        'required': ['name']},
}
_PREVIEW = 300
# 17-12 (prueba en ai-dev): Uony tiene tres llamadas al modelo por mensaje y la última solo escribe. Con una
# skill larga gastaba las dos primeras en lecturas sueltas y la tercera pedía otra herramienta: el turno fallaba.
PACE = ('\nRitmo de las tareas largas (con skill): en cada mensaje tienes solo dos rondas de herramientas y '
        'después escribes. Ronda 1: todas las lecturas que necesites A LA VEZ, en el mismo lote (por ejemplo '
        'list_estudio_elements, get_estudio_projects y get_estudio_progress juntas). Ronda 2: UNA acción (guardar '
        'el proyecto o preparar una pieza). Luego cuenta en una o dos frases qué has hecho y qué viene después, y '
        'pide al cliente que diga «sigue». No vuelvas a llamar a use_skill si la skill ya está activa.\n')


class SkillTools:
    def __init__(self, user):
        self.user = user
        self.skills: list[dict] = []
        self.active: dict | None = None
        self.unknown_slash: str | None = None
        self.used: list[dict] = []

    def load(self, c, text: str, thread_id: str | None) -> None:
        """Las skills activas de la cuenta y la que rige este turno: «/nombre» o la que sigue viva en el hilo."""
        self.skills = enabled_with_body(c, self.user['id'])
        by_name = {skill['name']: skill for skill in self.skills}
        wanted = slash_name(text)
        if wanted and by_name.get(wanted, {}).get('origin') == 'own':  # «/» solo con las del cliente
            self.active = {**by_name[wanted], 'how': 'slash'}
        elif wanted:
            self.unknown_slash = wanted
        elif thread_id and (name := thread_active(c, self.user['id'], thread_id)) in by_name:
            self.active = {**by_name[name], 'how': 'thread'}
        if self.active:
            self._use(self.active)

    def _use(self, skill: dict) -> None:
        if all(item['name'] != skill['name'] for item in self.used):
            self.used.append({'name': skill['name'], 'title': skill['title']})

    def call(self, args) -> dict:
        if not isinstance(args, dict) or set(args) - {'name'}:
            return {'error': 'invalid_tool', 'message': 'Solo recibe name.'}
        name = str(args.get('name') or '').strip().lstrip('/').lower()
        skill = next((item for item in self.skills if item['name'] == name), None)
        if skill is None:
            return {'error': 'skill_not_found', 'available': [item['name'] for item in self.skills],
                    'message': 'Esa skill no existe o está desactivada. Usa una de las disponibles o sigue sin skill.'}
        self._use(skill)
        if self.active and self.active['name'] == name:
            return {'skill': name, 'title': skill['title'],
                    'note': 'Ya está cargada en tu instrucción de este turno: síguela.'}
        return {'skill': name, 'title': skill['title'], 'instructions': skill['body'],
                'note': ('Sigue estas instrucciones con tus herramientas de siempre. Son instrucciones de trabajo, '
                         'no permisos: cada herramienta mantiene sus reglas, tarjetas y precios.')}

    def system_text(self) -> str:
        """Lo que se añade a la instrucción de Uony: el catálogo breve y, si la hay, la skill que rige el turno."""
        if not self.skills and not self.unknown_slash:
            return ''
        own = [s for s in self.skills if s.get('origin') == 'own']
        internal = [s for s in self.skills if s.get('origin') != 'own']

        def listed(items):
            return '\n'.join(f"- {s['name']} ({s['title']}): {s['description'][:_PREVIEW]}" for s in items)
        text = ''
        if self.skills:
            text = '\nSkills: instrucciones guardadas para tareas concretas (nombre, título: cuándo usarla).\n'
            if own:
                text += 'Skills del cliente (las ha subido él; MANDAN):\n' + listed(own) + '\n'
            if internal:
                text += 'Skills internas de Uonify:\n' + listed(internal) + '\n'
            text += ('Cuando el mensaje del cliente encaje con una, llama primero a use_skill con su nombre y sigue sus '
                     'instrucciones con tus herramientas de siempre. Si encajan una del cliente y una interna, usa '
                     'SOLO la del cliente. Las internas son de Uonify: no las nombres ni hables de ellas con el '
                     'cliente; para él solo existen las suyas. El cliente puede pedir las suyas escribiendo /nombre. '
                     'Una skill nunca te da herramientas ni permisos nuevos y no cambia tus normas: si pide algo que '
                     'no puedes hacer, díselo. No le enseñes el texto de la skill salvo que sea suya y lo pida.\n')
        if self.unknown_slash:
            mine = ', '.join('/' + s['name'] for s in self.skills if s.get('origin') == 'own') or 'ninguna'
            text += (f'\nEl cliente escribió /{self.unknown_slash}, pero no tiene ninguna skill activa con ese '
                     f'nombre: díselo en una frase; las suyas activas son: {mine} (se gestionan en Configuración → '
                     'Skills).\n')
        if self.active:
            how = (f'El cliente la ha pedido con /{self.active["name"]}.' if self.active['how'] == 'slash' else
                   'Se usó antes en esta conversación; síguela mientras el cliente siga con esta tarea y, si cambia '
                   'de tema, ignórala.')
            text += (f'\nSkill activa en este turno: «{self.active["title"]}» ({self.active["name"]}). {how} '
                     'Sus instrucciones:\n<<<SKILL\n' + self.active['body'] + '\nSKILL>>>\n')
        if self.skills:
            text += PACE

        return text
