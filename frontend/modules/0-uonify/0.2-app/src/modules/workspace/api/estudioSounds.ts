import { api } from '@/shared/api/client';

/**
 * Voces y Músicas de Estudio (18-12-2026) y la conexión de voz de Nexus. Contrato del servidor:
 *   GET    /api/uony/estudio/sounds                       → {sounds}
 *   GET    /api/uony/estudio/sounds/library               → {voices}: voces de la cuenta en uso
 *   POST   /api/uony/estudio/sounds/voices                {name, voiceId}
 *   POST   /api/uony/estudio/sounds/voices/clone          multipart: name, rights=true, description?, files ×1-5
 *   POST   /api/uony/estudio/sounds/music                 {name, quoteId}
 *   PATCH  /api/uony/estudio/sounds/{id}                  {name}
 *   DELETE /api/uony/estudio/sounds/{id}
 *   PUT    /api/uony/estudio/sounds/characters/{elementId} {soundId|null}
 *   GET|PUT|DELETE /api/uony/nexus/elevenlabs            ({apiKey} en PUT; nunca vuelve)
 */
export type EstudioSoundKind = 'voice' | 'music';

export interface EstudioSound {
  id: string;
  kind: EstudioSoundKind;
  name: string;
  source: 'library' | 'clone' | 'piece';
  description: string;
  createdAt: string;
  voiceId?: string;
  quoteId?: string;
  characters?: string[];
}

export interface LibraryVoice {
  voiceId: string;
  name: string;
  category: string;
  description: string;
  previewUrl: string | null;
  language: string | null;
}

export interface VoiceConnection {
  mode: 'uonify' | 'own';
  ready: boolean;
  tier: string;
  creditsLeft: number | null;
  checkedAt: string | null;
}

const SOUNDS = '/uony/estudio/sounds';
const NEXUS = '/uony/nexus/elevenlabs';
export const CLONE_MAX_FILES = 5;
export const CLONE_MAX_MB = 10;
export const CLONE_ACCEPT = 'audio/mpeg,audio/mp3,audio/wav,audio/x-wav,audio/mp4,audio/x-m4a,audio/m4a,audio/webm,audio/ogg,audio/flac';

const text = (value: unknown, max = 200): value is string => typeof value === 'string' && value.length <= max;

export function estudioSoundOf(value: unknown): EstudioSound | null {
  const v = value as Partial<EstudioSound> | null;
  if (!v || !text(v.id, 64) || (v.kind !== 'voice' && v.kind !== 'music') || !text(v.name, 120) || !v.name) return null;
  if (v.source !== 'library' && v.source !== 'clone' && v.source !== 'piece') return null;
  return {
    id: v.id, kind: v.kind, name: v.name, source: v.source, description: text(v.description) ? v.description : '',
    createdAt: text(v.createdAt, 64) ? v.createdAt : '',
    ...(v.kind === 'voice' && text(v.voiceId, 64) ? { voiceId: v.voiceId } : {}),
    ...(v.kind === 'music' && text(v.quoteId, 64) ? { quoteId: v.quoteId } : {}),
    ...(Array.isArray(v.characters) ? { characters: v.characters.filter(name => text(name, 120)) } : {}),
  };
}

function sound(data: { sound?: unknown } | null): EstudioSound {
  const parsed = estudioSoundOf(data?.sound);
  if (!parsed) throw new Error('Respuesta inesperada del servidor.');
  return parsed;
}

export async function listEstudioSounds(signal?: AbortSignal): Promise<EstudioSound[]> {
  const data = await api.get<{ sounds?: unknown }>(SOUNDS, { signal });
  return Array.isArray(data?.sounds) ? data.sounds.map(estudioSoundOf).filter((s): s is EstudioSound => s !== null) : [];
}

export async function listLibraryVoices(signal?: AbortSignal): Promise<LibraryVoice[]> {
  const data = await api.get<{ voices?: unknown }>(`${SOUNDS}/library`, { signal });
  return Array.isArray(data?.voices) ? data.voices.filter((v): v is LibraryVoice =>
    !!v && text((v as LibraryVoice).voiceId, 64) && text((v as LibraryVoice).name, 120)) : [];
}

export async function chooseVoice(name: string, voiceId: string): Promise<EstudioSound> {
  return sound(await api.post(`${SOUNDS}/voices`, { name: name.trim(), voiceId }));
}

export async function cloneVoice(name: string, files: File[], description = ''): Promise<EstudioSound> {
  const body = new FormData();
  body.append('name', name.trim());
  body.append('rights', 'true');
  if (description.trim()) body.append('description', description.trim());
  files.forEach(file => body.append('files', file));
  return sound(await api.post(`${SOUNDS}/voices/clone`, body));
}

export async function saveMusic(name: string, quoteId: string): Promise<EstudioSound> {
  return sound(await api.post(`${SOUNDS}/music`, { name: name.trim(), quoteId }));
}

export async function renameSound(id: string, name: string): Promise<EstudioSound> {
  return sound(await api.patch(`${SOUNDS}/${encodeURIComponent(id)}`, { name: name.trim() }));
}

export async function removeSound(id: string): Promise<void> {
  await api.delete(`${SOUNDS}/${encodeURIComponent(id)}`);
}

export async function setCharacterVoice(elementId: string, soundId: string | null): Promise<void> {
  await api.put(`${SOUNDS}/characters/${encodeURIComponent(elementId)}`, { soundId });
}

function connectionOf(data: { connection?: unknown } | null): VoiceConnection {
  const c = data?.connection as Partial<VoiceConnection> | undefined;
  return {
    mode: c?.mode === 'own' ? 'own' : 'uonify', ready: c?.ready === true, tier: text(c?.tier, 64) ? c.tier : '',
    creditsLeft: typeof c?.creditsLeft === 'number' ? c.creditsLeft : null,
    checkedAt: text(c?.checkedAt, 64) ? c.checkedAt : null,
  };
}

export async function getVoiceConnection(signal?: AbortSignal): Promise<VoiceConnection> {
  return connectionOf(await api.get(NEXUS, { signal }));
}

export async function connectOwnVoiceAccount(apiKey: string): Promise<VoiceConnection> {
  return connectionOf(await api.put(NEXUS, { apiKey: apiKey.trim() }));
}

export async function disconnectOwnVoiceAccount(): Promise<VoiceConnection> {
  return connectionOf(await api.delete(NEXUS));
}
