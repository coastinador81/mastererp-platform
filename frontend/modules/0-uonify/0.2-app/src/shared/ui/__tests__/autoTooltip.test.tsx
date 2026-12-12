import { act, fireEvent, render, screen } from '@testing-library/react';
import { IconButton, installAutoTooltip, tooltipTextFor } from '@/shared/ui';

function bubble(): HTMLElement {
  const node = document.querySelector<HTMLElement>('.pim-auto-tooltip');
  if (!node) throw new Error('sin capa de tooltip');
  return node;
}

function hover(element: Element) {
  fireEvent.pointerOver(element, { pointerType: 'mouse' });
  act(() => { vi.advanceTimersByTime(400); });
}

describe('tooltips automáticos en botones de icono', () => {
  let release: () => void;
  beforeEach(() => {
    vi.useFakeTimers();
    release = installAutoTooltip();
  });
  afterEach(() => {
    release();
    vi.useRealTimers();
  });

  test('un botón solo icono con aria-label muestra su nombre al pasar el ratón', () => {
    render(<button type="button" aria-label="Plegar Biblioteca"><svg aria-hidden="true" /></button>);
    hover(screen.getByRole('button', { name: 'Plegar Biblioteca' }));
    expect(bubble()).toHaveClass('is-visible');
    expect(bubble()).toHaveTextContent('Plegar Biblioteca');
  });

  test('el title pasa a tooltip del kit y deja de mostrarse el nativo', () => {
    render(<button type="button" title="Borrar"><svg aria-hidden="true" /></button>);
    const button = screen.getByRole('button', { name: 'Borrar' });
    hover(button);
    expect(bubble()).toHaveTextContent('Borrar');
    expect(button).not.toHaveAttribute('title');
    expect(button).toHaveAttribute('aria-label', 'Borrar');
  });

  test('un botón con texto visible no repite su texto', () => {
    render(<button type="button" aria-label="Descargar">Descargar</button>);
    expect(tooltipTextFor(screen.getByRole('button'))).toBe('');
  });

  test('respeta [data-tooltip] del kit y tooltip={false}', () => {
    render(<>
      <IconButton icon="x" label="Cerrar" />
      <IconButton icon="menu" label="Abrir el menú" tooltip={false} />
    </>);
    expect(tooltipTextFor(screen.getByRole('button', { name: 'Cerrar' }))).toBe('');
    expect(tooltipTextFor(screen.getByRole('button', { name: 'Abrir el menú' }))).toBe('');
  });

  test('se oculta al salir del botón', () => {
    render(<button type="button" aria-label="Cerrar"><svg aria-hidden="true" /></button>);
    const button = screen.getByRole('button', { name: 'Cerrar' });
    hover(button);
    fireEvent.pointerOut(button, { pointerType: 'mouse', relatedTarget: document.body });
    expect(bubble()).not.toHaveClass('is-visible');
  });
});
