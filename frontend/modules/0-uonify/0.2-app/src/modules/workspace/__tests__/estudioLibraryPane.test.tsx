import { fireEvent, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { ComponentProps } from 'react';
import { EstudioLibraryPane } from '../components/views/EstudioLibraryPane';

vi.mock('../components/views/EstudioLibrary', () => ({
  EstudioLibrary: ({ onCollapse }: { onCollapse?: () => void }) => (
    <aside aria-label="Biblioteca"><button type="button" onClick={onCollapse}>Ocultar la Biblioteca</button></aside>
  ),
}));

const props = {} as Omit<ComponentProps<typeof EstudioLibraryPane>, never>;

describe('Biblioteca plegable (13-12)', () => {
  beforeEach(() => sessionStorage.clear());

  it('se pliega, se despliega y lo recuerda al pasar a otra vista del Estudio', () => {
    const first = render(<EstudioLibraryPane {...props} />);
    fireEvent.click(screen.getByRole('button', { name: 'Ocultar la Biblioteca' }));
    expect(screen.getByRole('button', { name: 'Mostrar la Biblioteca' })).toBeInTheDocument();
    first.unmount();
    // Otra vista (Elementos) monta su propia Biblioteca: sigue plegada y tiene el mismo botón.
    render(<EstudioLibraryPane {...props} />);
    fireEvent.click(screen.getByRole('button', { name: 'Mostrar la Biblioteca' }));
    expect(screen.getByRole('button', { name: 'Ocultar la Biblioteca' })).toBeInTheDocument();
  });
});
