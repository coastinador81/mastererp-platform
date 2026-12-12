import { api } from '@/shared/api/client';

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

/**
 * Versiones x2–x4 de una pieza (boceto v3 de Estudio): las otras cotizaciones del mismo brief que Uony preparó en el
 * mismo turno. Solo lectura, sin coste.
 *   GET /api/uony/estudio/pieces/{quoteId}/variants → { quoteId, variants: string[] }
 */
export async function getPieceVariants(quoteId: string, signal?: AbortSignal): Promise<string[]> {
  const data = await api.get<{ variants?: unknown } | null>(`/uony/estudio/pieces/${encodeURIComponent(quoteId)}/variants`, { signal });
  const list = Array.isArray(data?.variants) ? data.variants : [];
  return list.filter((id): id is string => typeof id === 'string' && UUID.test(id) && id !== quoteId).slice(0, 3);
}
