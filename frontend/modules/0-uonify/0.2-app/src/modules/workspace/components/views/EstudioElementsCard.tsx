import { Plus } from 'lucide-react';
import { Link } from 'react-router';
import { ESTUDIO_ELEMENT_LABELS } from '../../api/estudioElements';
import type { EstudioElementsState } from '../../hooks/estudioElements';
import { EstudioElementCover } from './EstudioElementCover';

/** Dirección de la vista de Elementos del Estudio. */
export const ESTUDIO_ELEMENTS_PATH = '/espacio/estudio/elementos';
const SHOWN = 4;

/**
 * Tarjeta «Elementos» de la Biblioteca (boceto v3, paso 4.1): hasta cuatro elementos con la foto de cada uno (o su
 * inicial o el icono de su tipo mientras llega), «Ver todos» y «Nuevo», que abre el diálogo para crear uno con fotos.
 */
export function EstudioElementsCard({ state, active = false, onNew }: {
  state: EstudioElementsState;
  /** Se está viendo la vista de Elementos: la tarjeta se resalta. */
  active?: boolean;
  onNew: () => void;
}) {
  const { elements, loading, failed } = state;
  return (
    <section className={active ? 'estudio-elements-card is-active' : 'estudio-elements-card'} aria-labelledby="estudio-elements-card-title">
      <header>
        <h3 id="estudio-elements-card-title">Elementos</h3>
        <Link to={ESTUDIO_ELEMENTS_PATH} aria-current={active ? 'page' : undefined}>Ver todos</Link>
      </header>
      <ul>
        {elements.slice(0, SHOWN).map(element => (
          <li key={element.id} title={`${element.name} · ${ESTUDIO_ELEMENT_LABELS[element.type].one}`}>
            {/* 17-12-2026 (dueño): cada elemento se abre para editarlo o borrarlo. */}
            <Link className="estudio-element-new" to={ESTUDIO_ELEMENTS_PATH} state={{ openElement: element.id }}
              aria-label={`Abrir ${element.name} para editarlo o borrarlo`}>
              <span className="estudio-element-chip" aria-hidden="true"><EstudioElementCover element={element} /></span>
              <span className="estudio-element-chip-name">{element.name}</span>
            </Link>
          </li>
        ))}
        <li>
          <button type="button" className="estudio-element-new" onClick={onNew}>
            <span className="estudio-element-chip is-new" aria-hidden="true"><Plus size={18} strokeWidth={1.8} /></span>
            <span className="estudio-element-chip-name">Nuevo</span>
          </button>
        </li>
      </ul>
      {!elements.length && !loading && !failed ? <p className="estudio-elements-card-note">Guarda aquí personajes, productos u objetos y lugares.</p> : null}
      {failed && !elements.length ? <p className="estudio-elements-card-note" role="status">No se han podido cargar tus elementos.</p> : null}
    </section>
  );
}
