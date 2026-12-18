import { api } from '@/shared/api/client';
import { forgetSharedRead, sharedRead, withSignal } from './sharedRead';

/**
 * Ajustes de la próxima pieza (boceto v3 de Estudio): lo que el cliente elige en el chat antes de pedirla.
 *   GET /api/uony/estudio/next-piece → EstudioNextPiece
 *   PUT /api/uony/estudio/next-piece   {kind, aspect, model, duration, count} → lo guardado
 *   GET /api/uony/estudio/models     → EstudioModels (12-12, como Flow: «Auto (Uony)» y los modelos de cada tipo)
 * Guardarlos no cotiza ni crea nada; el servidor los aplica al preparar la pieza.
 */
export type EstudioPieceKind = 'image' | 'video' | 'voice' | 'music';

export interface EstudioNextPiece {
  kind: EstudioPieceKind;
  aspect: '16:9' | '9:16';
  /** El id del modelo elegido, o 'auto' (Uony elige). */
  model: string;
  /** El nombre comercial del modelo elegido («Veo 3.1 Fast», «Auto (Uony)»). */
  modelName?: string;
  /** Segundos de cada plano, entre los que admite el modelo elegido. */
  duration: number;
  /** Las duraciones que admite el modelo elegido (Veo: 4, 6 u 8 s). */
  durations: number[];
  /** Versiones de la misma pieza (x1 a x4): cada una es una pieza propia, con su precio. */
  count?: 1 | 2 | 3 | 4;
  /** Máximo aproximado en euros de una pieza así («0.62»), de la misma tabla que la tarjeta; null sin precio. */
  estimateEur?: string | null;
}

export interface EstudioModelOption {
  id: string;
  name: string;
  purpose: string;
  estimateEur: string | null;
  durations: number[];
}

export type EstudioModels = Record<EstudioPieceKind, EstudioModelOption[]>;

export const DEFAULT_NEXT_PIECE: EstudioNextPiece = {
  kind: 'video', aspect: '16:9', model: 'auto', modelName: 'Auto (Uony)', duration: 8, durations: [4, 6, 8],
};

const KIND_IDS: EstudioPieceKind[] = ['image', 'video', 'voice', 'music'];

function valid(value: unknown): value is EstudioNextPiece {
  const v = value as Partial<EstudioNextPiece> | null;
  return !!v && KIND_IDS.includes(v.kind as EstudioPieceKind) && (v.aspect === '16:9' || v.aspect === '9:16')
    && typeof v.model === 'string' && v.model.length > 0
    && Array.isArray(v.durations) && v.durations.length > 0 && v.durations.every(d => Number.isInteger(d))
    && typeof v.duration === 'number' && v.durations.includes(v.duration)
    && (v.count === undefined || [1, 2, 3, 4].includes(v.count));
}

function validModels(value: unknown): value is EstudioModels {
  const v = value as Partial<EstudioModels> | null;
  return !!v && KIND_IDS.every(kind => Array.isArray(v[kind]) && v[kind]!.every(option =>
    typeof option?.id === 'string' && typeof option.name === 'string' && typeof option.purpose === 'string'));
}

const NEXT_PIECE_PATH = '/uony/estudio/next-piece';
const MODELS_PATH = '/uony/estudio/models';

export function getEstudioNextPiece(signal?: AbortSignal): Promise<EstudioNextPiece> {
  return withSignal(sharedRead(NEXT_PIECE_PATH, async () => {
    const data = await api.get<unknown>(NEXT_PIECE_PATH);
    return valid(data) ? data : DEFAULT_NEXT_PIECE;
  }), signal);
}

export function getEstudioModels(signal?: AbortSignal): Promise<EstudioModels | null> {
  return withSignal(sharedRead(MODELS_PATH, async () => {
    const data = await api.get<unknown>(MODELS_PATH);
    return validModels(data) ? data : null;
  }), signal);
}

export async function saveEstudioNextPiece(value: EstudioNextPiece): Promise<EstudioNextPiece> {
  const { kind, aspect, model, duration, count = 1 } = value;
  forgetSharedRead(NEXT_PIECE_PATH);
  const data = await api.put<unknown>(NEXT_PIECE_PATH, { kind, aspect, model, duration, count });
  return valid(data) ? data : value;
}

const KIND_LABEL: Record<EstudioPieceKind, string> = { image: 'Imagen', video: 'Vídeo', voice: 'Voz', music: 'Música' };

/** «Vídeo · 16:9 · 8 s · Veo 3.1 Fast · x2»: el resumen del chip del compositor (x1 no se muestra). */
export function nextPieceLabel(value: EstudioNextPiece): string {
  const parts = value.kind === 'video' ? [KIND_LABEL.video, value.aspect, `${value.duration} s`]
    : value.kind === 'image' ? [KIND_LABEL.image, value.aspect] : [KIND_LABEL[value.kind]];
  const count = value.count && value.count > 1 ? [`x${value.count}`] : [];
  return [...parts, value.modelName ?? (value.model === 'auto' ? 'Auto (Uony)' : value.model), ...count].join(' · ');
}

/** «2,46»: el máximo de las N versiones, a partir del de una (el mismo cálculo que el texto de Uony). */
export function totalEur(estimate: string, count: number): string {
  return ((Math.round(Number(estimate) * 100) * count) / 100).toFixed(2).replace('.', ',');
}
