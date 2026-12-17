import { ApiError, api } from '@/shared/api/client';

/**
 * Proyectos con escenas del Estudio (boceto v3, pasos 6 y 7). Contrato de /api/uony/estudio/projects (11-12-2026) y
 * el paso 7 (15-12-2026): Alargar, Recortar, Voz y música y Unir, todo con el montaje de Uonify y sin coste. Crear
 * cada plano sigue siendo el «Crear» del cliente en el chat; aquí nada cotiza ni gasta.
 */
export type EstudioProjectState = 'borrador' | 'creandose' | 'lista';
export type EstudioScenePieceState = 'lista' | 'esperando' | 'fallida' | 'guardado_pendiente' | 'creandose';

export interface EstudioSceneVersion {
  quoteId: string;
  kind: 'imagen' | 'video' | 'voz' | 'musica';
  chosen: boolean;
  state: EstudioScenePieceState;
  jobId?: string | null;
}

export interface EstudioSceneTrim { inSec: number; outSec: number }

export interface EstudioProjectScene {
  id: string;
  position: number;
  title: string;
  direction: string;
  durationSec: number;
  elements: { id: string; type: string; name: string }[];
  trim: EstudioSceneTrim | null;
  /** pendiente · creandose · imagen_lista · lista · fallida · guardado_pendiente */
  state: string;
  stage: 'video' | 'imagen' | null;
  current: EstudioSceneVersion | null;
  versions: EstudioSceneVersion[];
}

export interface EstudioProjectHeader {
  id: string;
  title: string;
  /** Conversación de Uony donde nació el proyecto: al abrirlo, el chat de la derecha pasa a ella (17-12-2026). */
  threadId?: string | null;
  productLabel: string | null;
  aspect: '16:9' | '9:16';
  resolution: '720p' | '1080p';
  sceneCount: number;
  durationSec: number;
  state: EstudioProjectState;
  progress: { done: number; total: number; creatingScene: number | null };
  voiceQuoteId?: string | null;
  musicQuoteId?: string | null;
  montageId?: string | null;
  updatedAt: string;
}

export interface EstudioProject extends EstudioProjectHeader {
  scenes: EstudioProjectScene[];
}

const BASE = '/uony/estudio/projects';

function project(data: unknown): EstudioProject {
  const value = (data as { project?: EstudioProject } | null)?.project;
  if (!value || typeof value.id !== 'string' || !Array.isArray(value.scenes)) {
    throw new ApiError(502, data, 'El Estudio devolvió una respuesta inesperada. Inténtalo de nuevo.');
  }
  return value;
}

export async function listEstudioProjects(signal?: AbortSignal): Promise<EstudioProjectHeader[]> {
  const data = await api.get<{ projects?: unknown } | null>(BASE, { signal });
  const list = data && Array.isArray(data.projects) ? data.projects : [];
  return list.filter((item): item is EstudioProjectHeader => !!item && typeof (item as EstudioProjectHeader).id === 'string');
}

const at = (id: string) => `${BASE}/${encodeURIComponent(id)}`;

export async function getEstudioProject(id: string, signal?: AbortSignal): Promise<EstudioProject> {
  return project(await api.get(at(id), { signal }));
}

/** Cambia el orden de las escenas (arrastrar en la fila de Escenas): van todas, en el orden nuevo. */
export async function reorderEstudioScenes(id: string, sceneIds: string[]): Promise<EstudioProject> {
  return project(await api.post(`${at(id)}/scenes/reorder`, { sceneIds }));
}

/** Edita el título o la indicación de una escena (lo que Uony usará al crearla). */
export async function editEstudioScene(id: string, sceneId: string, fields: { title?: string; direction?: string }): Promise<EstudioProject> {
  return project(await api.patch(`${at(id)}/scenes/${encodeURIComponent(sceneId)}`, fields));
}

/** Alargar: una pieza lista de la Biblioteca (vídeo o imagen) entra como escena nueva al final. */
export async function extendEstudioProject(id: string, quoteId: string, title: string): Promise<EstudioProject> {
  return project(await api.post(`${at(id)}/extend`, { quoteId, title }));
}

/** Recortar: el tramo de la escena que entra al unir (null lo quita). */
export async function trimEstudioScene(id: string, sceneId: string, trim: EstudioSceneTrim | null): Promise<EstudioProject> {
  return project(await api.patch(`${at(id)}/scenes/${encodeURIComponent(sceneId)}`, { trim }));
}

/** Voz y música: una de cada, o null para quitarla. Solo se cambia lo que se envía. */
export async function setEstudioProjectAudio(id: string, audio: { voiceQuoteId?: string | null; musicQuoteId?: string | null }): Promise<EstudioProject> {
  return project(await api.patch(`${at(id)}/audio`, audio));
}

/** Unir: prepara el montaje del proyecto; se arranca con startMontage(montageId). */
export async function prepareEstudioProjectMontage(id: string, threadId?: string | null): Promise<{ montageId: string; project: EstudioProject }> {
  const data = await api.post<{ montageId?: unknown; project?: unknown }>(`${at(id)}/montage`, threadId ? { threadId } : undefined);
  if (!data || typeof data.montageId !== 'string') {
    throw new ApiError(502, data, 'El Estudio devolvió una respuesta inesperada. Inténtalo de nuevo.');
  }
  return { montageId: data.montageId, project: project(data) };
}

/** «Proyecto · 3 escenas · 24 s · 16:9 · 720p» */
/** Segundos como se escriben en español: «12,5», «8». */
export function formatSeconds(seconds: number): string {
  return (Math.round(seconds * 10) / 10).toLocaleString('es-ES');
}

export function estudioProjectDetail(p: EstudioProjectHeader): string {
  const scenes = p.sceneCount === 1 ? '1 escena' : `${p.sceneCount} escenas`;
  return ['Proyecto', scenes, `${formatSeconds(p.durationSec)} s`, p.aspect, p.resolution].join(' · ');
}

export const ESTUDIO_PROJECT_STATE_LABEL: Record<EstudioProjectState, string> = {
  borrador: 'Borrador', creandose: 'Creándose', lista: 'Listo',
};
