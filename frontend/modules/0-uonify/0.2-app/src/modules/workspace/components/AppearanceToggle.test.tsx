import { act, fireEvent, render, screen, cleanup } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import userEvent from '@testing-library/user-event';
import { APPEARANCE_KEY, AppearanceToggle } from './AppearanceToggle';

let systemDark = false;
let onSystemChange: (() => void) | undefined;
beforeEach(() => {
  localStorage.clear();
  systemDark = false;
  vi.stubGlobal('matchMedia', vi.fn(() => ({
    matches: systemDark,
    addEventListener: (_: string, listener: () => void) => { onSystemChange = listener; },
    removeEventListener: vi.fn(),
  })));
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });
const theme = () => document.documentElement.dataset.uonifyTheme;

describe('Apariencia del espacio', () => {
  it('cambia y conserva la elección al volver a montar', () => {
    const view = render(<AppearanceToggle />);
    expect(theme()).toBe('light');
    fireEvent.click(screen.getByRole('button', { name: 'Activar modo oscuro' }));
    expect(theme()).toBe('dark');
    expect(screen.getByRole('button')).toHaveAttribute('aria-pressed', 'true');
    expect(localStorage.getItem(APPEARANCE_KEY)).toBe('dark');
    view.unmount();
    expect(theme()).toBeUndefined();
    render(<AppearanceToggle />);
    expect(theme()).toBe('dark');
    fireEvent.click(screen.getByRole('button', { name: 'Activar modo claro' }));
    expect(theme()).toBe('light');
  });
  it('respeta el sistema hasta que se elige una preferencia', () => {
    systemDark = true;
    render(<AppearanceToggle />);
    expect(theme()).toBe('dark');
    systemDark = false;
    act(() => onSystemChange?.());
    expect(theme()).toBe('light');
    systemDark = true;
    act(() => onSystemChange?.());
    expect(theme()).toBe('dark');
    fireEvent.click(screen.getByRole('button', { name: 'Activar modo claro' }));
    expect(theme()).toBe('light');
    systemDark = true;
    act(() => onSystemChange?.());
    expect(theme()).toBe('light');
  });
  it('sincroniza otra pestaña y la eliminación de la preferencia', () => {
    render(<AppearanceToggle />);
    localStorage.setItem(APPEARANCE_KEY, 'dark');
    fireEvent(window, new StorageEvent('storage', { key: APPEARANCE_KEY }));
    expect(theme()).toBe('dark');
    localStorage.clear();
    fireEvent(window, new StorageEvent('storage', { key: null }));
    expect(theme()).toBe('light');
  });
  it('permite cambiar aunque el almacenamiento falle', () => {
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => { throw new Error('blocked'); });
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => { throw new Error('blocked'); });
    render(<AppearanceToggle />);
    fireEvent.click(screen.getByRole('button'));
    expect(theme()).toBe('dark');
  });
  it('se puede activar con teclado: Enter y espacio', async () => {
    const user = userEvent.setup();
    render(<AppearanceToggle />);
    await user.tab();
    expect(screen.getByRole('button')).toHaveFocus();
    await user.keyboard('{Enter}');
    expect(theme()).toBe('dark');
    await user.keyboard(' ');
    expect(theme()).toBe('light');
  });
  it('restaura el atributo anterior al desmontarse', () => {
    document.documentElement.dataset.uonifyTheme = 'light';
    const view = render(<AppearanceToggle />);
    fireEvent.click(screen.getByRole('button'));
    view.unmount();
    expect(theme()).toBe('light');
    document.documentElement.removeAttribute('data-uonify-theme');
  });
});
