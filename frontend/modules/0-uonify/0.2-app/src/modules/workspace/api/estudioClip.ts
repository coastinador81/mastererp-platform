import { ApiError, api } from '@/shared/api/client';
import { apiUrl } from '@/shared/api/config';
import { estudioCardOf, type EstudioCard } from '../model/estudioCard';

/**
 * Contrato HTTP del «clip simple» del Estudio (motor clips-only 090) — FIJADO por Super Computer
 * (v1, 28-10; nota `sc-contrato-http-clip-simple-v1-20261028.md`). El frontend cablea estas 5 rutas; la tool
 * conversacional (reapunte 084→090) la lleva SC. Flujo de la maqueta validada: subir foto → cotizar («Ver precio»)
 * → autorizar+confirmar («Generar», 2 actos tras 1 botón) → estado («Creando…») → preview («Listo», Drive del cliente).
 *
 * AUTH por SESIÓN (cookie HttpOnly) + CSRF por Origin (require_origin). El user NUNCA va en el body; `thread_id`
 * y los ids van en la ruta. Body estricto (rechaza campos extra).
 *
 * CARD-SAFE (D-PROTECCIÓN): € nunca USD; nada de gs://, model-id, project-id ni hashes VISIBLES. `requestSha256`
 * es un TOKEN DE PROTOCOLO que el cliente REENVÍA (authorize/confirm), nunca se muestra.
 *
 * Vídeo desde texto (dueño, 28-11-2026): la tarjeta «Para crear» llega ya cotizada con el turno escrito de Uony y
 * su «Crear» usa authorize y confirmations; su estado se lee por la cotización (`clipQuoteJob`), sin efectos.
 * Falla cerrado: si el backend no devuelve una forma válida, no se continúa con algo a medias (no se simula éxito).
 */

// Veo solo soporta 16:9 y 9:16 para vídeo (SC 28-10; 1:1 es para la imagen principal, otro flujo).
export type ClipAspectRatio = '16:9' | '9:16';
/**
 * Estado del job / de la escena que emite el backend (inglés). F10 (contrato SC 29-10, status HONESTO): distingue
 * entre un fallo SIN gasto y un vídeo ya generado+COBRADO cuya entrega al Drive queda pendiente. Se traduce a la UI
 * con `sceneStateFromStatus`.
 * - `queued` / `creating`: en curso (aún no entregado).
 * - `ready`: clip entregado al Drive del cliente.
 * - `failed`: fallo PRE-POST (0 €, nada generado) — el ÚNICO estado «sin coste».
 * - `generated_delivery_pending`: vídeo generado y COBRADO, entrega en curso/reintentable. NUNCA «sin coste».
 * - `generated_delivery_failed`: vídeo generado y COBRADO, la entrega falló (recuperable). NUNCA «sin coste»;
 *   acompaña un `deliveryReason` card-safe (para telemetría; NO se muestra al cliente).
 * Regla dura del backend: si hubo POST (gasto) el estado JAMÁS es `failed`. */
export type ClipStatusState = 'queued' | 'creating' | 'ready' | 'failed' | 'generated_delivery_pending' | 'generated_delivery_failed';

export interface ClipQuoteRequest {
  /** assetId OPACO de la foto ya subida (owned-input). */
  assetId: string;
  aspectRatio: ClipAspectRatio;
  durationSeconds: number;
  resolution: string;
}
export interface ClipAuthorization { jobId: string; requestSha256: string; status: 'queued' }
export interface ClipConfirmation { status: 'confirmed' }
export interface ClipScene { index: number; title: string; state: ClipStatusState }
export interface ClipStatus {
  jobId: string;
  status: ClipStatusState;
  scenes: ClipScene[];
  /** Motivo card-safe del fallo de entrega (p. ej. `veo_poll_name_mismatch:...`) en `generated_delivery_failed`.
   *  Es para telemetría/soporte; NUNCA se muestra al cliente (D-PROTECCIÓN). */
  deliveryReason?: string;
}
/**
 * F11a (contrato SC 29-10): último job del hilo, para REHIDRATAR la tarjeta al montar el Estudio SIN depender del
 * asset en memoria (tras recargar, el job vive y la tarjeta se recupera). Mismo gate card-safe que status; 404 = no
 * hay job en el hilo. `createdAt` ISO opcional (no se muestra). */
export interface ClipLatest extends ClipStatus { createdAt?: string }
export interface ClipPreview { fileId: string }

/**
 * Estado de una COTIZACIÓN y de su trabajo (contrato del paso 5 del vídeo desde texto: `quote_job_status`, en
 * backend/modules/0-uonify/0.2-app/app/creative_clips_only_clip_status.py). Sin trabajo: `quoted` («Crear» aún puede
 * autorizarla) o `expired` (caducada o calculada con otra tabla de precios: hay que pedir el precio de nuevo).
 * `expired` llega también, sin jobId, cuando el trabajo se autorizó, nunca se confirmó y la cotización caducó: un
 * reintento de «Crear» daría 400. Con trabajo, los estados del clip más `unconfirmed` (autorizada sin confirmación
 * vigente: al montar, «Crear» aún puede autorizar y confirmar) y `google_no_video` (Google terminó sin vídeo: error o
 * filtro de contenido; no hay nada que reproducir y Google puede cobrarlo). Una confirmación que caducó sin despacho
 * llega como `failed` (terminal y sin coste: «Crear» no la renueva); no tiene un estado propio. */
export type ClipQuoteJobState = 'quoted' | 'expired' | 'unconfirmed' | 'queued' | 'creating' | 'generated_delivery_pending'
  | 'generated_delivery_failed' | 'google_no_video' | 'ready' | 'failed' | 'stalled';
/** `jobId` solo cuando ya hay trabajo; es un token para sondear y entregar, nunca se muestra. */
export interface ClipQuoteJob { quoteId: string; status: ClipQuoteJobState; jobId?: string }

/**
 * Hilo DEDICADO del clip — CONTRATO B de SC (28-10; modelo de hilo = dedicado, decisión del dueño). El clip NO opera
 * sobre el hilo del chat sino sobre uno propio = `estudio-clip:<chatThreadId>`. El frontend lo COMPONE y lo pasa como
 * `thread_id` a /quote y /authorize (/confirm /status); el backend FALLA-CERRADO con 400 si el hilo no empieza por este
 * prefijo. La tarjeta que devuelve /quote ya trae `threadId` = el dedicado. El draft fantasma del chat desaparece.
 *
 * CONDICIÓN DURA (garantía del frontend): ningún id de hilo del CHAT empieza por este prefijo — `newThreadId()` siempre
 * emite «thread-…» (verificado en pruebas). El `threadId` de onboarding (`FirstIntentDelivery`) lo asigna el backend;
 * esa mitad de la invariante la garantiza SC. Idempotente: no re-prefija un hilo ya dedicado.
 */
export const ESTUDIO_CLIP_THREAD_PREFIX = 'estudio-clip:';
export function estudioClipThreadId(chatThreadId: string): string {
  return chatThreadId.startsWith(ESTUDIO_CLIP_THREAD_PREFIX) ? chatThreadId : `${ESTUDIO_CLIP_THREAD_PREFIX}${chatThreadId}`;
}

const base = (threadId: string) => `/uony/threads/${encodeURIComponent(threadId)}/creative-clips`;

const text = (value: unknown): value is string => typeof value === 'string' && value.length > 0;
const STATES: ClipStatusState[] = ['queued', 'creating', 'ready', 'failed', 'generated_delivery_pending', 'generated_delivery_failed'];
const QUOTE_STATES: ClipQuoteJobState[] = ['quoted', 'expired', 'unconfirmed', 'queued', 'creating', 'generated_delivery_pending',
  'generated_delivery_failed', 'google_no_video', 'ready', 'failed', 'stalled'];
// Sin jobId: sin trabajo todavía, o (`expired`) autorizada sin confirmar con la cotización caducada.
const WITHOUT_JOB: ClipQuoteJobState[] = ['quoted', 'expired'];

function bad(data: unknown): ApiError {
  return new ApiError(502, data, 'El Estudio devolvió una respuesta inesperada. Inténtalo de nuevo.');
}

/** Valida la forma card-safe de un estado de job (compartida por `status` y `latest`). */
function isClipStatus(s: unknown): s is ClipStatus {
  const v = s as Partial<ClipStatus> | null;
  if (!v || !text(v.jobId) || !STATES.includes(v.status as ClipStatusState) || !Array.isArray(v.scenes)) return false;
  for (const scene of v.scenes) {
    if (typeof scene?.index !== 'number' || !text(scene.title) || !STATES.includes(scene.state)) return false;
  }
  return v.deliveryReason === undefined || text(v.deliveryReason);
}

/** 1) POST .../quote — «Ver precio». Devuelve un `estudioCard` kind='plan'. No crea job ni gasta. OJO: el estado
 *  legítimo «sin precio» (rates vacías / backend inerte) llega como plan con `maxEur`=null y `quoteId`=null —NO es un
 *  error—: la tarjeta lo pinta «sin precio» con Crear deshabilitado. Solo se rechaza una forma que NO sea un plan. */
export async function quoteClip(threadId: string, req: ClipQuoteRequest, signal?: AbortSignal): Promise<EstudioCard> {
  const resp = await api.post<unknown>(`${base(threadId)}/quote`, req, { signal });
  // Se valida con el MISMO guard card-safe de las tarjetas (role='assistant' solo para satisfacer la firma).
  const card = estudioCardOf(resp, 'assistant');
  if (!card || card.kind !== 'plan') throw bad(resp);
  return card;
}

/** 2) POST .../quotes/{quoteId}/authorize — «Generar» acto 1 (crea el job; no gasta). Body VACÍO: el backend
 *  deriva el request_id del quote_id del PATH (Opción A, anti-tamper server-side). */
export async function authorizeClip(threadId: string, quoteId: string, signal?: AbortSignal): Promise<ClipAuthorization> {
  const a = await api.post<ClipAuthorization>(`${base(threadId)}/quotes/${encodeURIComponent(quoteId)}/authorize`, {}, { signal });
  if (!a || !text(a.jobId) || !text(a.requestSha256) || a.status !== 'queued') throw bad(a);
  return a;
}

/** 3) POST .../confirmations — «Generar» acto 2 (abre el gasto; «una confirmación = un clip»). */
export async function confirmClip(threadId: string, jobId: string, requestSha256: string, signal?: AbortSignal): Promise<ClipConfirmation> {
  const c = await api.post<ClipConfirmation>(`${base(threadId)}/confirmations`, { jobId, requestSha256 }, { signal });
  if (!c || c.status !== 'confirmed') throw bad(c);
  return c;
}

/** 4) GET .../jobs/{jobId}/status — «Creando…» / «Listo» / entrega (polling; sin SSE). */
export async function clipStatus(threadId: string, jobId: string, signal?: AbortSignal): Promise<ClipStatus> {
  const s = await api.get<ClipStatus>(`${base(threadId)}/jobs/${encodeURIComponent(jobId)}/status`, { signal });
  if (!isClipStatus(s)) throw bad(s);
  return s;
}

/** 4b) GET .../jobs/latest — F11a/F11c: el ÚLTIMO job del hilo para REHIDRATAR la tarjeta al montar, sin depender
 *  del asset en memoria. Pide `?include=terminal` para recuperar también `ready`/`failed`/entrega. 404 = no hay job
 *  en el hilo → devuelve `null` (el contenedor muestra la subida normal). No crea nada ni gasta. */
export async function clipLatest(threadId: string, signal?: AbortSignal): Promise<ClipLatest | null> {
  try {
    const s = await api.get<ClipLatest>(`${base(threadId)}/jobs/latest`, { params: { include: 'terminal' }, signal });
    if (!isClipStatus(s) || ((s as ClipLatest).createdAt !== undefined && !text((s as ClipLatest).createdAt))) throw bad(s);
    return s as ClipLatest;
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) return null;
    throw error;
  }
}

/** 4c) GET .../quotes/{quoteId}/job — el estado de la cotización de la tarjeta del chat y de su trabajo. Solo lee
 *  (cookie de sesión, sin Origin): sirve para recuperar la tarjeta al recargar y para sondear después de «Crear». A
 *  diferencia de `jobs/{jobId}/status`, distingue `google_no_video` de una entrega fallida. Falla cerrado: otra
 *  cotización, un estado desconocido o un jobId que falta o sobra son una respuesta inesperada. */
export async function clipQuoteJob(threadId: string, quoteId: string, signal?: AbortSignal): Promise<ClipQuoteJob> {
  const q = await api.get<Partial<ClipQuoteJob> | null>(`${base(threadId)}/quotes/${encodeURIComponent(quoteId)}/job`, { signal });
  return readQuoteJob(quoteId, q);
}

/**
 * Lecturas de cotización agrupadas (pruebas de ai-dev, 17-12-2026): la Biblioteca montaba ~40 tarjetas y cada una
 * pedía su `quotes/{quoteId}/job` por separado (3-9 s cada una, las piezas salían de una en una). Las lecturas que
 * llegan en el mismo instante viajan juntas en UNA petición (`GET /uony/estudio/library/jobs`). Si esa lectura
 * agrupada falla (o una pieza vuelve con error), esa pieza se lee sola como antes: mismo resultado y mismos errores.
 */
const BATCH_WAIT_MS = 15;
const BATCH_MAX = 60;
interface PendingQuoteJob { threadId: string; quoteId: string; signal?: AbortSignal; resolve: (job: ClipQuoteJob) => void; reject: (error: unknown) => void }
const pendingQuoteJobs: PendingQuoteJob[] = [];
let batchTimer: ReturnType<typeof setTimeout> | null = null;

function readQuoteJob(quoteId: string, q: Partial<ClipQuoteJob> | null): ClipQuoteJob {
  const status = q?.status as ClipQuoteJobState;
  if (!q || q.quoteId !== quoteId || !QUOTE_STATES.includes(status)) throw bad(q);
  if (WITHOUT_JOB.includes(status)) {
    if (q.jobId !== undefined) throw bad(q);
    return { quoteId, status };
  }
  if (!text(q.jobId)) throw bad(q);
  return { quoteId, status, jobId: q.jobId };
}

async function flushQuoteJobs(): Promise<void> {
  batchTimer = null;
  const batch = pendingQuoteJobs.splice(0, BATCH_MAX);
  if (pendingQuoteJobs.length) batchTimer = setTimeout(() => { void flushQuoteJobs(); }, 0);
  if (!batch.length) return;
  const single = (p: PendingQuoteJob) => { clipQuoteJob(p.threadId, p.quoteId, p.signal).then(p.resolve, p.reject); };
  if (batch.length === 1) { single(batch[0]); return; }
  try {
    const items = batch.map(p => `${p.threadId}~${p.quoteId}`).join(',');
    const data = await api.get<{ items?: Array<Partial<ClipQuoteJob> & { threadId?: string; error?: string }> } | null>(
      '/uony/estudio/library/jobs', { params: { items } });
    const found = new Map((data?.items ?? []).map(item => [`${item.threadId}~${item.quoteId}`, item]));
    for (const p of batch) {
      const item = found.get(`${p.threadId}~${p.quoteId}`);
      if (!item || item.error) { single(p); continue; }
      try { p.resolve(readQuoteJob(p.quoteId, item)); } catch { single(p); }
    }
  } catch {
    batch.forEach(single);
  }
}

/** Como `clipQuoteJob`, pero agrupada con las demás lecturas del mismo instante. */
export function batchedClipQuoteJob(threadId: string, quoteId: string, signal?: AbortSignal): Promise<ClipQuoteJob> {
  return new Promise<ClipQuoteJob>((resolve, reject) => {
    if (signal?.aborted) { reject(new DOMException('Aborted', 'AbortError')); return; }
    let settled = false;
    const onAbort = () => { if (!settled) { settled = true; reject(new DOMException('Aborted', 'AbortError')); } };
    signal?.addEventListener('abort', onAbort, { once: true });
    const done = <T,>(fn: (value: T) => void) => (value: T) => {
      signal?.removeEventListener('abort', onAbort);
      if (!settled) { settled = true; fn(value); }
    };
    pendingQuoteJobs.push({ threadId, quoteId, signal, resolve: done(resolve), reject: done(reject) });
    if (!batchTimer) batchTimer = setTimeout(() => { void flushQuoteJobs(); }, BATCH_WAIT_MS);
  });
}

/** 5) POST /api/uony/estudio/clips/{jobId}/preview — «Listo» (reproductor nativo en el Drive del cliente). */
export async function clipPreview(jobId: string, signal?: AbortSignal): Promise<ClipPreview> {
  const p = await api.post<ClipPreview>(`/uony/estudio/clips/${encodeURIComponent(jobId)}/preview`, undefined, { signal });
  if (!p || !text(p.fileId)) throw bad(p);
  return p;
}

/** La pieza en el Google Cloud del cliente (11-12-2026): se ve y se descarga desde su bucket, sin esperar a Drive. */
export interface ClipCloud { mimeType: string; fileName: string; folderUrl: string; driveFileId: string | null }

/** 6) GET /api/uony/estudio/clips/{jobId}/cloud — tipo, carpeta de su consola de Cloud y, si ya la guardó, su Drive. */
export async function clipCloud(jobId: string, signal?: AbortSignal, title?: string): Promise<ClipCloud> {
  // El título da nombre legible a la pieza en su carpeta de tipo del Cloud (video/, imagen/, voz/, musica/).
  const query = title?.trim() ? `?title=${encodeURIComponent(title.trim().slice(0, 120))}` : '';
  const c = await api.get<Partial<ClipCloud> | null>(`/uony/estudio/clips/${encodeURIComponent(jobId)}/cloud${query}`, { signal });
  if (!c || !text(c.mimeType) || !text(c.fileName) || typeof c.folderUrl !== 'string'
    || !c.folderUrl.startsWith('https://console.cloud.google.com/')) throw bad(c);
  const drive = typeof c.driveFileId === 'string' && /^[A-Za-z0-9_-]{10,128}$/.test(c.driveFileId) ? c.driveFileId : null;
  return { mimeType: c.mimeType, fileName: c.fileName, folderUrl: c.folderUrl, driveFileId: drive };
}

/** URL de la pieza servida desde el bucket del cliente (misma sesión). `download`: la baja como archivo. */
export function clipMediaUrl(jobId: string, download = false, title?: string): string {
  const named = download && title?.trim() ? `&title=${encodeURIComponent(title.trim().slice(0, 120))}` : '';
  return apiUrl(`/uony/estudio/clips/${encodeURIComponent(jobId)}/media${download ? `?download=1${named}` : ''}`);
}

/** Piezas que el cliente borró de su Biblioteca (boceto v3, 11-12-2026), por su cotización. */
export async function hiddenEstudioPieces(signal?: AbortSignal): Promise<string[]> {
  const data = await api.get<{ quoteIds?: unknown } | null>('/uony/estudio/pieces/hidden', { signal });
  const ids = data && Array.isArray(data.quoteIds) ? data.quoteIds : [];
  return ids.filter((id): id is string => typeof id === 'string');
}

/** Borra una pieza: sale de la Biblioteca, ya no se puede reutilizar y sus archivos se borran de su Google Cloud. */
export async function deleteEstudioPiece(quoteId: string, signal?: AbortSignal): Promise<void> {
  await api.delete(`/uony/estudio/pieces/${encodeURIComponent(quoteId)}`, { signal });
}

/** Código de error card-safe del backend (409 `creative_input_not_owned`, 400 `not_authorizable`/`not_confirmable`, etc.). */
export function estudioClipErrorCode(error: unknown): string | null {
  if (error instanceof ApiError) {
    const data = error.data as { error?: unknown } | null;
    if (data && typeof data.error === 'string') return data.error;
  }
  return null;
}

/** Puerto inyectable: la app usa las rutas HTTP reales; la maqueta/pruebas inyectan un stub con respuestas del contrato. */
export interface EstudioClipClient {
  quote(threadId: string, req: ClipQuoteRequest, signal?: AbortSignal): Promise<EstudioCard>;
  authorize(threadId: string, quoteId: string, signal?: AbortSignal): Promise<ClipAuthorization>;
  confirm(threadId: string, jobId: string, requestSha256: string, signal?: AbortSignal): Promise<ClipConfirmation>;
  status(threadId: string, jobId: string, signal?: AbortSignal): Promise<ClipStatus>;
  /** F11c: último job del hilo para rehidratar al montar (null = no hay job). */
  latest(threadId: string, signal?: AbortSignal): Promise<ClipLatest | null>;
  /** Estado de la cotización de la tarjeta del chat y de su trabajo (sin efectos). */
  quoteJob(threadId: string, quoteId: string, signal?: AbortSignal): Promise<ClipQuoteJob>;
  preview(jobId: string, signal?: AbortSignal): Promise<ClipPreview>;
  /** La pieza en su Google Cloud. Opcional: sin él (maquetas, pruebas antiguas) se sigue el camino de Drive. */
  cloud?(jobId: string, signal?: AbortSignal, title?: string): Promise<ClipCloud>;
}

/** Cliente REAL (rutas HTTP del contrato v1). */
export const httpEstudioClipClient: EstudioClipClient = {
  quote: quoteClip,
  authorize: authorizeClip,
  confirm: confirmClip,
  status: clipStatus,
  latest: clipLatest,
  quoteJob: batchedClipQuoteJob,
  preview: clipPreview,
  cloud: clipCloud,
};
