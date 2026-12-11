import { useMemo, useState, type KeyboardEvent, type RefObject } from 'react';
import { ESTUDIO_ELEMENT_LABELS, estudioElementHandle, type EstudioElement } from '../../api/estudioElements';
import { useEstudioElements } from '../../hooks/estudioElements';
import { EstudioElementMark } from '../views/EstudioElementMark';

/**
 * «@» en el chat (11-12-2026, decisión del dueño, como en Flow): al escribir @ aparecen los Elementos del Estudio del
 * cliente (personajes, productos u objetos y lugares). Al elegir uno se escribe su nombre @ en el mensaje; Uony pasa
 * sus fotos como referencia a la imagen o al vídeo.
 */

const TOKEN = /(^|\s)@([^\s@]{0,60})$/;
const SHOWN = 6;
const key = (value: string) => value.toLocaleLowerCase('es').normalize('NFD').replace(/[^a-z0-9]/g, '');

/** El @ que se está escribiendo justo antes del cursor, o null. */
export function mentionQuery(text: string, caret: number): { start: number; query: string } | null {
  const match = TOKEN.exec(text.slice(0, caret));
  if (!match) return null;
  return { start: caret - match[2].length - 1, query: match[2] };
}

/** Los elementos que encajan con lo escrito tras la @, por nombre. */
export function mentionMatches(elements: EstudioElement[], query: string): EstudioElement[] {
  const wanted = key(query);
  return elements.filter(element => key(element.name).includes(wanted)).slice(0, SHOWN);
}

export function useElementMentions(draft: RefObject<HTMLTextAreaElement | null>, text: string, setText: (value: string) => void) {
  const { elements } = useEstudioElements();
  const [caret, setCaret] = useState(0);
  const [selected, setSelected] = useState(0);
  const [closedAt, setClosedAt] = useState<string | null>(null);

  const mention = useMemo(() => mentionQuery(text, Math.min(caret, text.length)), [text, caret]);
  const matches = useMemo(() => (mention ? mentionMatches(elements, mention.query) : []), [elements, mention]);
  const open = !!mention && matches.length > 0 && closedAt !== `${mention.start}:${text}`;
  const current = Math.min(selected, Math.max(0, matches.length - 1));

  const track = () => { setCaret(draft.current?.selectionStart ?? text.length); };

  const choose = (element: EstudioElement) => {
    if (!mention) return;
    const handle = `${estudioElementHandle(element.name)} `;
    const end = mention.start + 1 + mention.query.length;
    const next = text.slice(0, mention.start) + handle + text.slice(end);
    setText(next);
    const position = mention.start + handle.length;
    setCaret(position);
    requestAnimationFrame(() => { draft.current?.focus(); draft.current?.setSelectionRange(position, position); });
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
      if (mention) setClosedAt(`${mention.start}:${text}`);
      return true;
    }
    return false;
  };

  const menu = open ? (
    <ul className="composer-mentions" role="listbox" aria-label="Elementos del Estudio">
      {matches.map((element, index) => (
        <li key={element.id} role="option" aria-selected={index === current}>
          <button type="button" className={index === current ? 'is-selected' : undefined}
            onMouseDown={event => { event.preventDefault(); choose(element); }}>
            <EstudioElementMark element={element} />
            <strong>{estudioElementHandle(element.name)}</strong>
            <small>{ESTUDIO_ELEMENT_LABELS[element.type].one}</small>
          </button>
        </li>
      ))}
    </ul>
  ) : null;

  return { menu, onKeyDown, track };
}
