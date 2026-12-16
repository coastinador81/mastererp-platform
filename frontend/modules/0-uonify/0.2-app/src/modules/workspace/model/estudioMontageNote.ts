/** Aviso de Uony en la conversación al unir un proyecto (16-12-2026): «Estoy uniendo tus escenas…» y el vídeo. */
export interface EstudioMontageNote {
  montageId: string;
  title: string;
  withAudio: boolean;
  scenes: { title: string; kind: 'video' | 'image'; jobId: string }[];
}

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const isRecord = (value: unknown): value is Record<string, unknown> => typeof value === 'object' && value !== null;
const short = (value: unknown, max: number): value is string => typeof value === 'string' && value.length > 0 && value.length <= max;

/** Solo un aviso bien formado de Uony; cualquier otra cosa se ignora. */
export function estudioMontageOf(value: unknown, role: unknown): EstudioMontageNote | undefined {
  if (role !== 'assistant' || !isRecord(value)) return undefined;
  if (!short(value.montageId, 36) || !UUID.test(value.montageId) || !short(value.title, 160)) return undefined;
  if (!Array.isArray(value.scenes) || value.scenes.length > 12) return undefined;
  const scenes = value.scenes.every(scene => isRecord(scene) && short(scene.title, 160) && short(scene.jobId, 200)
    && (scene.kind === 'video' || scene.kind === 'image'));
  if (!scenes) return undefined;
  return { montageId: value.montageId, title: value.title, withAudio: value.withAudio === true,
    scenes: value.scenes as EstudioMontageNote['scenes'] };
}
