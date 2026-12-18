/**
 * 18-12-2026 (pruebas de arranque en ai-dev): al abrir /espacio la barra del chat y Estudio se montan dos veces seguidas
 * y cada montaje pedía otra vez Elementos, modelos y la siguiente pieza (6 lecturas donde bastan 3). Esta capa reparte
 * una misma lectura entre quien la pida a la vez o en los SHARED_READ_MS siguientes. Cualquier cambio (crear, editar,
 * borrar, guardar) debe llamar a `forgetSharedRead` para que la siguiente lectura vaya al servidor. Un fallo no se guarda.
 */
export const SHARED_READ_MS = 2000;

const entries = new Map<string, { at: number; value: Promise<unknown> }>();

// Otra cuenta en la misma pestaña nunca ve lo leído para la anterior.
if (typeof window !== 'undefined') window.addEventListener('uonify:identity-changed', () => entries.clear());

export function sharedRead<T>(key: string, read: () => Promise<T>, now: () => number = Date.now): Promise<T> {
  const hit = entries.get(key);
  if (hit && now() - hit.at < SHARED_READ_MS) return hit.value as Promise<T>;
  const value = read();
  entries.set(key, { at: now(), value });
  value.catch(() => { if (entries.get(key)?.value === value) entries.delete(key); });
  return value;
}

export function forgetSharedRead(key?: string): void {
  if (key === undefined) entries.clear();
  else entries.delete(key);
}

/** Espera la lectura compartida, pero quien la pidió puede dejar de esperarla sin cortarla para los demás. */
export function withSignal<T>(value: Promise<T>, signal?: AbortSignal): Promise<T> {
  if (!signal) return value;
  if (signal.aborted) return Promise.reject(new DOMException('Aborted', 'AbortError'));
  return new Promise<T>((resolve, reject) => {
    const stop = () => reject(new DOMException('Aborted', 'AbortError'));
    signal.addEventListener('abort', stop, { once: true });
    value.then(
      result => { signal.removeEventListener('abort', stop); resolve(result); },
      error => { signal.removeEventListener('abort', stop); reject(error); },
    );
  });
}
