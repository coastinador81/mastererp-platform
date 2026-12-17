import { useMemo, useState, type KeyboardEvent, type RefObject } from 'react';
import { useSkills, type UonySkill } from '@/modules/settings';

/**
 * «/» en el chat (dueño, 17-12-2026, como en Claude): al empezar el mensaje con / aparecen las skills activas del
 * cliente (Configuración → Skills). Al elegir una se escribe «/nombre » y Uony la sigue en ese mensaje.
 */

const TOKEN = /^\s*\/([a-z0-9-]{0,64})$/i;
const SHOWN = 6;

/** La «/» que se está escribiendo al principio del mensaje, o null. */
export function commandQuery(text: string, caret: number): { start: number; query: string } | null {
  const match = TOKEN.exec(text.slice(0, caret));
  if (!match) return null;
  return { start: caret - match[1].length - 1, query: match[1].toLowerCase() };
}

/** Las skills activas que encajan con lo escrito tras la «/», por nombre o título. */
export function commandMatches(skills: UonySkill[], query: string): UonySkill[] {
  return skills.filter(skill => skill.enabled && (skill.name.includes(query)
    || skill.title.toLocaleLowerCase('es').includes(query))).slice(0, SHOWN);
}

export function useSkillCommands(draft: RefObject<HTMLTextAreaElement | null>, text: string, setText: (value: string) => void, enabled = true) {
  const command = useMemo(() => commandQuery(text, text.length), [text]);
  const { data } = useSkills(enabled && !!command);
  const [selected, setSelected] = useState(0);
  const [closedAt, setClosedAt] = useState<string | null>(null);
  const matches = useMemo(() => (command && data ? commandMatches(data, command.query) : []), [data, command]);
  const open = !!command && matches.length > 0 && closedAt !== text;
  const current = Math.min(selected, Math.max(0, matches.length - 1));

  const choose = (skill: UonySkill) => {
    if (!command) return;
    const next = `${text.slice(0, command.start)}/${skill.name} `;
    setText(next);
    requestAnimationFrame(() => { draft.current?.focus(); draft.current?.setSelectionRange(next.length, next.length); });
  };

  /** Teclas del listado. Devuelve true si la tecla era suya (el compositor no debe enviar). */
  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>): boolean => {
    if (!open) return false;
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault();
      const step = event.key === 'ArrowDown' ? 1 : -1;
      setSelected((current + step + matches.length) % matches.length);
      return true;
    }
    if (event.key === 'Enter' || event.key === 'Tab') {
      event.preventDefault();
      choose(matches[current]);
      return true;
    }
    if (event.key === 'Escape') {
      event.preventDefault();
      setClosedAt(text);
      return true;
    }
    return false;
  };

  const menu = open ? (
    <ul className="composer-mentions composer-skills" role="listbox" aria-label="Skills de Uony">
      {matches.map((skill, index) => (
        <li key={skill.name} role="option" aria-selected={index === current}>
          <button type="button" className={index === current ? 'is-selected' : undefined}
            onMouseDown={event => { event.preventDefault(); choose(skill); }}>
            <strong>/{skill.name}</strong>
            <small>{skill.title}</small>
            <span className="composer-skill-description">{skill.description}</span>
          </button>
        </li>
      ))}
    </ul>
  ) : null;

  return { menu, onKeyDown };
}
