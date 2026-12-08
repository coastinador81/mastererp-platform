import { ApiError, errorMessage } from '@/shared/api/client';

/**
 * Utilidades de las llamadas de Atributos: tiempo máximo (los timeouts de axios
 * del original), respuestas tipo Lambda ({ body: string }) y mensajes de error.
 */

/** Aviso de tiempo agotado (en el original, «timeout of 60000ms exceeded» de axios). */
export const timeoutText = (ms: number) => `La operación ha superado el tiempo máximo de espera (${Math.round(ms / 1000)} s).`;

/** Ejecuta `run` con una señal que aborta a los `ms` milisegundos. */
export async function timed<T>(ms: number, run: (signal: AbortSignal) => Promise<T>): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), ms);
  try {
    return await run(controller.signal);
  } catch (error) {
    // El corte lo redacta el navegador, y en inglés: vale el texto de la web.
    if (controller.signal.aborted) throw new Error(timeoutText(ms), { cause: error });
    throw error;
  } finally {
    clearTimeout(timer);
  }
}

/** Una respuesta de Lambda trae el resultado en `body` (texto JSON u objeto). */
export function unwrapBody<T = Record<string, unknown>>(data: unknown): T {
  const raw = (data ?? {}) as { body?: unknown };
  if (typeof raw.body === 'string') {
    try {
      return JSON.parse(raw.body) as T;
    } catch {
      return {} as T;
    }
  }
  if (raw.body && typeof raw.body === 'object') return raw.body as T;
  return raw as T;
}

/** Lo que no redacta el servidor lo redacta la web, en español: nunca el texto del navegador («Failed to fetch», «signal timed out»). Vacío si no hay nada que decir. */
export function localErrorText(error: unknown): string {
  // Sin texto del servidor: «La petición ha fallado (N).» (en el original, «Request failed with status code N»).
  if (error instanceof ApiError) return error.message;
  return errorMessage(error, '');
}

/** error.response.data.error || error.response.data.message || el texto de la web (como axios, en español). */
export function apiErrorText(error: unknown): string {
  if (error instanceof ApiError) {
    const data = (error.data ?? {}) as { error?: unknown; message?: unknown };
    if (typeof data.error === 'string' && data.error) return data.error;
    if (typeof data.message === 'string' && data.message) return data.message;
  }
  return localErrorText(error);
}
