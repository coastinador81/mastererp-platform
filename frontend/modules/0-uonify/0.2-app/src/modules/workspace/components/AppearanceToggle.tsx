import { useLayoutEffect, useState } from 'react';
import '../styles/appearance.css';

export const APPEARANCE_KEY = 'uonify.appearance';
type Theme = 'light' | 'dark';
const isTheme = (value: string | null): value is Theme => value === 'light' || value === 'dark';

function savedTheme(): Theme | null {
  try {
    const value = localStorage.getItem(APPEARANCE_KEY);
    return isTheme(value) ? value : null;
  } catch { return null; }
}
function preferredTheme(): Theme {
  return savedTheme() ?? (window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
}

/** Apariencia del espacio; no modifica el sitio público ni la autenticación. */
export function AppearanceToggle() {
  const [theme, setTheme] = useState<Theme>(preferredTheme);
  useLayoutEffect(() => {
    const root = document.documentElement;
    const previous = root.getAttribute('data-uonify-theme');
    const media = window.matchMedia?.('(prefers-color-scheme: dark)');
    const sync = () => setTheme(preferredTheme());
    const onStorage = (event: StorageEvent) => {
      if (event.key === APPEARANCE_KEY || event.key === null) sync();
    };
    media?.addEventListener('change', sync);
    window.addEventListener('storage', onStorage);
    return () => {
      media?.removeEventListener('change', sync);
      window.removeEventListener('storage', onStorage);
      if (previous === null) root.removeAttribute('data-uonify-theme');
      else root.setAttribute('data-uonify-theme', previous);
    };
  }, []);
  useLayoutEffect(() => {
    document.documentElement.dataset.uonifyTheme = theme;
  }, [theme]);

  const label = theme === 'dark' ? 'Activar modo claro' : 'Activar modo oscuro';
  return (
    <button type="button" className="appearance-toggle" aria-label={label}
      aria-pressed={theme === 'dark'} title={label} onClick={() => {
        const next = theme === 'dark' ? 'light' : 'dark';
        try { localStorage.setItem(APPEARANCE_KEY, next); } catch { /* Sigue disponible en esta sesión. */ }
        setTheme(next);
      }}>
      <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor"
        strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        {theme === 'dark' ? <><circle cx="12" cy="12" r="4" /><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5" /></>
          : <path d="M20.8 13A9 9 0 0 1 11 3.2 9 9 0 1 0 20.8 13Z" />}
      </svg>
    </button>
  );
}
