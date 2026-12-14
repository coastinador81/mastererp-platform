import { api } from '@/shared/api/client';

export type SocialNetworkId = 'youtube' | 'tiktok' | 'facebook' | 'instagram' | 'threads' | 'linkedin' | 'x';
/** app_pending: la red aún no ha aprobado la app de Uonify; no se puede conectar todavía. */
export type SocialStatus = 'app_pending' | 'disconnected' | 'connected' | 'reauthorize';
export interface SocialNetwork { id: SocialNetworkId; name: string; status: SocialStatus; account?: string; privateOnly?: boolean }
export interface SocialPublication { id: string; network: SocialNetworkId; status: 'queued' | 'publishing' | 'published' | 'failed'; url?: string | null; error?: string; message?: string }
/** La pieza: jobId (pieza de Estudio en el Google Cloud del cliente) o fileId (MP4 de su Drive), solo uno. */
export interface PublishRequest { jobId?: string; fileId?: string; title: string; caption?: string; requestId: string }

const base = '/connections/social';
/** Contrato de Nexus · redes sociales. Publicar es siempre un clic del cliente; Uony no publica. */
export const socialApi = {
  networks: (signal?: AbortSignal) => api.get<{ networks: SocialNetwork[] }>(base, { signal }),
  start: (network: SocialNetworkId) => api.post<{ authUrl: string; flowId: string }>(`${base}/${network}/start`, { popup: true }),
  flow: (flowId: string, signal?: AbortSignal) => api.get<{ status: 'pending' | 'success' | 'error'; error?: string }>(`${base}/flows/${flowId}`, { signal }),
  disconnect: (network: SocialNetworkId) => api.delete<{ network: SocialNetwork }>(`${base}/${network}`),
  publish: (network: SocialNetworkId, body: PublishRequest) => api.post<{ publication: SocialPublication }>(`${base}/${network}/publications`, body),
  publication: (id: string, signal?: AbortSignal) => api.get<{ publication: SocialPublication }>(`${base}/publications/${id}`, { signal }),
};
