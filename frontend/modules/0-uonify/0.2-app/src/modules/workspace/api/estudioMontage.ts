import { ApiError, api } from '@/shared/api/client';
import { apiUrl } from '@/shared/api/config';

/**
 * Montaje del Estudio (11-12-2026): une las piezas listas del hilo (vídeos e imágenes en orden, voz en off y música
 * debajo) con el motor de montaje de Uonify. No tiene coste para el cliente. La tarjeta «Para montar» llega con el
 * turno de Uony y trae su id opaco en `quoteId`; «Montar» llama a `start` y después se sondea `status`.
 * AUTH por sesión + CSRF por Origin, como el resto del Estudio.
 * 16-12-2026: el vídeo unido se guarda en el Google Cloud del cliente (`hasMedia`) y se ve al momento desde ahí; los
 * montajes antiguos siguen con el fileId de su Drive.
 */
export type MontageState = 'plan' | 'running' | 'delivering' | 'ready' | 'failed';
export interface MontageStatus {
  state: MontageState;
  step?: string | null;
  fileId?: string | null;
  seconds?: number | null;
  message?: string | null;
  /** Paso real mientras se prepara (16-12): pieza k de N y su tipo (video, image, voice, music). */
  piece?: number | null;
  pieces?: number | null;
  pieceKind?: string | null;
  hasMedia?: boolean;
  folderUrl?: string | null;
}

/** El MP4 del montaje leído de su Google Cloud (Range); con `download` se descarga como archivo. */
export function montageMediaUrl(id: string, download = false): string {
  return apiUrl(`/uony/estudio/montages/${encodeURIComponent(id)}/media${download ? '?download=1' : ''}`);
}

const STATES: MontageState[] = ['plan', 'running', 'delivering', 'ready', 'failed'];

function parse(data: unknown): MontageStatus {
  const value = data as MontageStatus | null;
  if (!value || typeof value !== 'object' || !STATES.includes(value.state)) {
    throw new ApiError(502, data, 'El Estudio devolvió una respuesta inesperada. Inténtalo de nuevo.');
  }
  if (value.fileId !== undefined && value.fileId !== null && !/^[A-Za-z0-9_-]{10,128}$/.test(value.fileId)) {
    throw new ApiError(502, data, 'El Estudio devolvió una respuesta inesperada. Inténtalo de nuevo.');
  }
  if (value.folderUrl && !value.folderUrl.startsWith('https://console.cloud.google.com/')) value.folderUrl = null;
  return value;
}

export async function montageStatus(id: string, signal?: AbortSignal): Promise<MontageStatus> {
  return parse(await api.get<MontageStatus>(`/uony/estudio/montages/${encodeURIComponent(id)}`, { signal }));
}

export async function startMontage(id: string, signal?: AbortSignal): Promise<MontageStatus> {
  return parse(await api.post<MontageStatus>(`/uony/estudio/montages/${encodeURIComponent(id)}/start`, undefined, { signal }));
}

export interface EstudioMontageClient {
  status(id: string, signal?: AbortSignal): Promise<MontageStatus>;
  start(id: string, signal?: AbortSignal): Promise<MontageStatus>;
}

export const httpEstudioMontageClient: EstudioMontageClient = { status: montageStatus, start: startMontage };
