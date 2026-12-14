import { useState, type ComponentProps } from 'react';
import { PanelLeftOpen } from 'lucide-react';
import { EstudioLibrary } from './EstudioLibrary';

const HIDDEN_KEY = 'uonify:estudio-library-hidden';

function readHidden(): boolean {
  try {
    return window.sessionStorage.getItem(HIDDEN_KEY) === '1';
  } catch {
    return false;
  }
}

function saveHidden(hidden: boolean) {
  try {
    window.sessionStorage.setItem(HIDDEN_KEY, hidden ? '1' : '0');
  } catch {
    // Sin almacenamiento (modo privado estricto) solo dura mientras se ve la vista.
  }
}

/**
 * La Biblioteca del Estudio con su botón para plegarla (13-12-2026): la misma en la vista de piezas y en la de
 * Elementos, que antes no lo tenía. Plegada o no se recuerda al pasar de una vista a otra.
 */
export function EstudioLibraryPane(props: Omit<ComponentProps<typeof EstudioLibrary>, 'onCollapse'>) {
  const [hidden, setHidden] = useState(readHidden);
  const change = (next: boolean) => { saveHidden(next); setHidden(next); };
  if (hidden) {
    return (
      <aside className="estudio-library is-collapsed" aria-label="Biblioteca oculta">
        <button type="button" className="estudio-icon-button" aria-label="Mostrar la Biblioteca" title="Mostrar la Biblioteca"
          onClick={() => change(false)}>
          <PanelLeftOpen size={17} strokeWidth={1.8} aria-hidden="true" />
        </button>
      </aside>
    );
  }
  return <EstudioLibrary {...props} onCollapse={() => change(true)} />;
}
