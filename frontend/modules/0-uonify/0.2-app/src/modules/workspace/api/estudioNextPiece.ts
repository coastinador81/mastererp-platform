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
  /** Segundos de cada plano, hasta el máximo del modelo de esa calidad. */
  duration: number;
  /** Las duraciones que admite el modelo de esa calidad (Veo: 4, 6 u 8 s). */
  durations: number[];
  /** Versiones de la misma pieza (x1 a x4): cada una es una pieza propia, con su precio. */
  count?: 1 | 2 | 3 | 4;
  /** Máximo aproximado en euros de una pieza así («0.62»), de la misma tabla que la tarjeta; null sin precio. */
  estimateEur?: string | null;
}

export const DEFAULT_NEXT_PIECE: EstudioNextPiece = { kind: 'video', aspect: '16:9', quality: 'media', duration: 8, durations: [4, 6, 8] };

function valid(value: unknown): value is EstudioNextPiece {
  const v = value as Partial<EstudioNextPiece> | null;
  return !!v && (v.kind === 'image' || v.kind === 'video') && (v.aspect === '16:9' || v.aspect === '9:16')
    && (v.quality === 'alta' || v.quality === 'media' || v.quality === 'baja')
    && Array.isArray(v.durations) && v.durations.length > 0 && v.durations.every(d => Number.isInteger(d))
    && typeof v.duration === 'number' && v.durations.includes(v.duration)
    && (v.count === undefined || [1, 2, 3, 4].includes(v.count));
}

export async function getEstudioNextPiece(signal?: AbortSignal): Promise<EstudioNextPiece> {
  const data = await api.get<unknown>('/uony/estudio/next-piece', { signal });
  return valid(data) ? data : DEFAULT_NEXT_PIECE;
}

export async function saveEstudioNextPiece(value: EstudioNextPiece): Promise<EstudioNextPiece> {
  const { kind, aspect, quality, duration, count = 1 } = value;
  const data = await api.put<unknown>('/uony/estudio/next-piece', { kind, aspect, quality, duration, count });
  return valid(data) ? data : value;
}

/** «Vídeo · 16:9 · 8 s · Calidad media · x2»: el resumen del chip del compositor (x1 no se muestra). */
export function nextPieceLabel(value: EstudioNextPiece): string {
  const parts = value.kind === 'image' ? ['Imagen', value.aspect] : ['Vídeo', value.aspect, `${value.duration} s`];
  const count = value.count && value.count > 1 ? [`x${value.count}`] : [];
  return [...parts, `Calidad ${value.quality}`, ...count].join(' · ');
}

/** «2,46»: el máximo de las N versiones, a partir del de una (el mismo cálculo que el texto de Uony). */
export function totalEur(estimate: string, count: number): string {
  return ((Math.round(Number(estimate) * 100) * count) / 100).toFixed(2).replace('.', ',');
}
