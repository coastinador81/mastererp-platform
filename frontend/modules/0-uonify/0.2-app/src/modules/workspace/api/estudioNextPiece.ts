import { api } from '@/shared/api/client';

/**
 * Ajustes de la próxima pieza (boceto v3 de Estudio): lo que el cliente elige en el chat antes de pedirla.
 *   GET /api/uony/estudio/next-piece → EstudioNextPiece
 *   PUT /api/uony/estudio/next-piece   EstudioNextPiece → lo guardado
 * Guardarlos no cotiza ni crea nada; el servidor los aplica al preparar la imagen o el vídeo.
 */
export interface EstudioNextPiece {
  kind: 'image' | 'video';
  aspect: '16:9' | '9:16';
  quality: 'alta' | 'media' | 'baja';
}

export const DEFAULT_NEXT_PIECE: EstudioNextPiece = { kind: 'video', aspect: '16:9', quality: 'media' };

function valid(value: unknown): value is EstudioNextPiece {
  const v = value as Partial<EstudioNextPiece> | null;
  return !!v && (v.kind === 'image' || v.kind === 'video') && (v.aspect === '16:9' || v.aspect === '9:16')
    && (v.quality === 'alta' || v.quality === 'media' || v.quality === 'baja');
}

export async function getEstudioNextPiece(signal?: AbortSignal): Promise<EstudioNextPiece> {
  const data = await api.get<unknown>('/uony/estudio/next-piece', { signal });
  return valid(data) ? data : DEFAULT_NEXT_PIECE;
}

export async function saveEstudioNextPiece(value: EstudioNextPiece): Promise<EstudioNextPiece> {
  const data = await api.put<unknown>('/uony/estudio/next-piece', value);
  return valid(data) ? data : value;
}

/** «Vídeo · 16:9 · Calidad media»: el resumen del chip del compositor. */
export function nextPieceLabel(value: EstudioNextPiece): string {
  return [value.kind === 'image' ? 'Imagen' : 'Vídeo', value.aspect, `Calidad ${value.quality}`].join(' · ');
}
