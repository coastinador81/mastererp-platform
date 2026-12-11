import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { errorMessage } from '@/shared/api/client';
import { clipMediaUrl, estudioClipErrorCode, httpEstudioClipClient, type ClipQuoteJob, type EstudioClipClient } from '../api/estudioClip';
import type { EstudioCard } from '../model/estudioCard';
import { chatClipCreatingCard, chatClipPhase, chatClipPolls, chatClipResultCard, mediaKindOf, type ChatClipCloudMedia, type ChatClipPhase } from '../model/chatClip';
import { MAX_POLLS, POLL_MS, sceneStateFromStatus } from './estudioClip';

/**
 * «Crear» de la tarjeta «Para crear» del chat (vídeo desde texto, dueño 28-11-2026; motor 090). Reutiliza del clip de
 * la foto (useEstudioClip) el cliente HTTP, el ritmo del sondeo, la entrega perezosa honesta a Drive y las tarjetas
 * aprobadas. No reutiliza su cotización ni su rehidratación por jobs/latest: esta tarjeta llega ya cotizada con el
 * turno, sin foto, y su estado se lee por su quoteId (GET …/quotes/{quoteId}/job) al montar, también al recargar, y
 * para sondear después del clic.
 *
 * Puerta del dinero: solo `create()`, el clic del cliente en «Crear», autoriza y confirma; el modelo no tiene ninguna
 * vía. authorize es idempotente por cotización: un segundo clic devuelve el mismo trabajo, nunca otro.
 * Honestidad: si el clic falla, se vuelve a leer el estado antes de decir nada; «no se te ha cobrado nada» solo sale
 * cuando la lectura confirma que no hay nada en marcha.
 */

// NOT_CHARGED es el texto aprobado del clip de la foto; los otros dos esperan el visto bueno del dueño.
export const CHAT_CLIP_NOT_CHARGED = 'No se pudo generar esta vez. Vuelve a intentarlo; no se te ha cobrado nada.';
export const CHAT_CLIP_UNKNOWN = 'No he podido comprobar tu vídeo. Vuelve a comprobarlo en un momento.';
export const CHAT_CLIP_DRIVE_FAILED = 'No se pudo guardar en tu Drive ahora. Tu pieza sigue en tu Google Cloud; vuelve a intentarlo en un momento.';
export const CHAT_CLIP_SLOW = 'Tu vídeo está tardando más de lo normal. Vuelve a comprobarlo más tarde.';

// Fallos de la entrega a Drive que piden reconectar: el mensaje del servidor (card-safe) dice qué hacer.
const RECONNECT = new Set(['cloud_not_ready', 'drive_not_ready', 'account_mismatch']);
// Fallos de la lectura cuyo mensaje del servidor (card-safe) se enseña tal cual.
const SERVER_MESSAGES = new Set(['pilot_only', 'status_not_found']);

const live = (ctrl: AbortController) => !ctrl.signal.aborted;

function readError(error: unknown): string {
  const code = estudioClipErrorCode(error);
  return code && SERVER_MESSAGES.has(code) ? errorMessage(error, CHAT_CLIP_UNKNOWN) : CHAT_CLIP_UNKNOWN;
}

/** Un clic que falló: su código y el error, para decir la verdad después de volver a leer el estado. */
interface CreateFailure { code: string | null; error: unknown }

export interface UseChatClipArgs {
  /** La tarjeta «Para crear» del turno (card-safe): título, escena, metadatos y precio. */
  plan: EstudioCard;
  /** Su cotización (model/chatClip.chatClipQuoteId). */
  quoteId: string;
  /** Inyectable en pruebas; por defecto, las rutas HTTP reales. Tiene que ser estable entre renders. */
  client?: EstudioClipClient;
}

export interface UseChatClipResult {
  phase: ChatClipPhase;
  /** La tarjeta «Creando» o la de resultado, con el título del turno; null en el resto de fases. */
  card: EstudioCard | null;
  /** El texto del error o, en `delivering`, lo que el cliente tiene que hacer (reconectar). */
  message: string | null;
  /** Ya hay trabajo: un error deja de ser «Para crear». */
  hasJob: boolean;
  /** «Crear»: authorize y confirmations, y después el sondeo. Solo desde `plan`. */
  create: () => void;
  /** Vuelve a leer el estado o a pedir la entrega a Drive. No crea ni cobra nada. */
  recheck: () => void;
  /** «Guardar en Drive» (11-12-2026): copia la pieza de su Cloud a su Drive solo si el cliente lo pulsa. */
  saveToDrive: () => void;
  /** Estado de ese guardado: en curso y, si falló, qué hacer. */
  drive: { saving: boolean; message: string | null };
}

export function useChatClip({ plan, quoteId, client = httpEstudioClipClient }: UseChatClipArgs): UseChatClipResult {
  const threadId = plan.threadId;
  const [phase, setPhase] = useState<ChatClipPhase>('checking');
  const [job, setJob] = useState<ClipQuoteJob | null>(null);
  const [fileId, setFileId] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [cloud, setCloud] = useState<ChatClipCloudMedia | null>(null);
  const [drive, setDrive] = useState<{ saving: boolean; message: string | null }>({ saving: false, message: null });
  const abort = useRef<AbortController | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  // En esta sesión ya se confirmó: si después la cotización sigue `unconfirmed`, la confirmación no prendió.
  const confirmed = useRef(false);

  const stopTimer = () => { if (timer.current) { clearTimeout(timer.current); timer.current = null; } };
  const cleanup = useCallback(() => { stopTimer(); abort.current?.abort(); abort.current = null; }, []);
  useEffect(() => cleanup, [cleanup]);

  // Entrega perezosa a su Drive: solo con el fileId pasa a `ready` y al reproductor. Si falta reconectar, lo dice
  // el servidor; si no, «Guardándose en tu Drive» con «Comprobar de nuevo», como el clip de la foto.
  const fetchDrive = useCallback((jobId: string, ctrl: AbortController) => {
    client.preview(jobId, ctrl.signal)
      .then(p => { if (live(ctrl)) { setFileId(p.fileId); setMessage(null); setPhase('ready'); } })
      .catch(error => {
        if (!live(ctrl)) return;
        const code = estudioClipErrorCode(error);
        setMessage(code && RECONNECT.has(code) ? errorMessage(error, CHAT_CLIP_UNKNOWN) : null);
        setPhase('delivering');
      });
  }, [client]);

  // 11-12-2026 (dueño): la pieza ya está en el Google Cloud del cliente en cuanto termina; se enseña desde allí al
  // momento, con Descargar y Abrir carpeta en Cloud. Drive pasa a ser opcional (saveToDrive). Si Cloud no responde,
  // se sigue el camino de antes (Drive) para no dejar al cliente sin su pieza.
  const fetchPreview = useCallback((jobId: string, ctrl: AbortController) => {
    if (!client.cloud) { fetchDrive(jobId, ctrl); return; }
    client.cloud(jobId, ctrl.signal, plan.title)
      .then(c => {
        if (!live(ctrl)) return;
        setCloud({ mediaUrl: clipMediaUrl(jobId), downloadUrl: clipMediaUrl(jobId, true, plan.title), cloudFolderUrl: c.folderUrl, mediaKind: mediaKindOf(c.mimeType) });
        setFileId(c.driveFileId);
        setMessage(null);
        setPhase('ready');
      })
      .catch(error => {
        if (!live(ctrl)) return;
        if (estudioClipErrorCode(error) === 'cloud_not_ready') {
          setMessage(errorMessage(error, CHAT_CLIP_UNKNOWN));
          setPhase('delivering');
          return;
        }
        fetchDrive(jobId, ctrl);
      });
  }, [client, fetchDrive, plan.title]);

  // Lee el estado por la cotización y lo sigue hasta un estado final (bucle local, como el clip de la foto, para no
  // auto-referenciar un useCallback). Con `failure` (primera lectura tras un clic fallido), si no hay nada en marcha
  // se dice que no se ha cobrado; si hay trabajo, manda su estado.
  const follow = useCallback((ctrl: AbortController, failure?: CreateFailure) => {
    const pump = (attempt: number) => {
      const failed = attempt === 0 ? failure : undefined;
      client.quoteJob(threadId, quoteId, ctrl.signal)
        .then(q => {
          if (!live(ctrl)) return;
          setJob(q);
          const next = chatClipPhase(q.status, confirmed.current);
          if (failed && next === 'plan') {
            setMessage(failed.code === 'pilot_only' ? errorMessage(failed.error, CHAT_CLIP_NOT_CHARGED) : CHAT_CLIP_NOT_CHARGED);
            setPhase('error');
            return;
          }
          setMessage(null);
          setPhase(next);
          if (next === 'delivering' && q.jobId) { fetchPreview(q.jobId, ctrl); return; }
          if (!chatClipPolls(q.status)) return;
          if (attempt + 1 >= MAX_POLLS) { setMessage(CHAT_CLIP_SLOW); setPhase('error'); return; }
          timer.current = setTimeout(() => pump(attempt + 1), POLL_MS);
        })
        .catch(error => {
          if (!live(ctrl)) return;
          setMessage(failed?.code === 'pilot_only' ? errorMessage(failed.error, CHAT_CLIP_UNKNOWN) : readError(error));
          setPhase('error');
        });
    };
    pump(0);
  }, [client, threadId, quoteId, fetchPreview]);

  // Al montar (y al recargar), el estado sale de la cotización: nunca se ofrece «Crear» sin haberlo leído.
  useEffect(() => {
    const ctrl = new AbortController();
    abort.current = ctrl;
    follow(ctrl);
    return () => { ctrl.abort(); stopTimer(); };
  }, [follow]);

  const create = useCallback(() => {
    if (phase !== 'plan') return;
    cleanup();
    const ctrl = new AbortController();
    abort.current = ctrl;
    setMessage(null);
    setPhase('authorizing');
    // Cuerpo de authorize VACÍO: el servidor deriva la petición de la cotización (re-POST idempotente).
    client.authorize(threadId, quoteId, ctrl.signal)
      .then(a => client.confirm(threadId, a.jobId, a.requestSha256, ctrl.signal).then(() => a.jobId))
      .then(jobId => {
        if (!live(ctrl)) return;
        confirmed.current = true;
        setJob({ quoteId, status: 'queued', jobId }); // ya hay trabajo, aunque la lectura siguiente falle
        follow(ctrl);
      })
      .catch(error => { if (live(ctrl)) follow(ctrl, { code: estudioClipErrorCode(error), error }); });
  }, [phase, client, threadId, quoteId, cleanup, follow]);

  const recheck = useCallback(() => {
    cleanup();
    const ctrl = new AbortController();
    abort.current = ctrl;
    if (job?.status === 'ready' && job.jobId) fetchPreview(job.jobId, ctrl);
    else follow(ctrl);
  }, [job, cleanup, fetchPreview, follow]);

  const saveToDrive = useCallback(() => {
    const jobId = job?.jobId;
    if (!jobId || drive.saving || fileId) return;
    setDrive({ saving: true, message: null });
    client.preview(jobId)
      .then(p => { setFileId(p.fileId); setDrive({ saving: false, message: null }); })
      .catch(error => {
        const code = estudioClipErrorCode(error);
        setDrive({ saving: false, message: code && RECONNECT.has(code) ? errorMessage(error, CHAT_CLIP_DRIVE_FAILED) : CHAT_CLIP_DRIVE_FAILED });
      });
  }, [client, job, drive.saving, fileId]);

  const card = useMemo<EstudioCard | null>(() => {
    if (phase === 'creating' && job && chatClipPolls(job.status)) return chatClipCreatingCard(plan, sceneStateFromStatus(job.status));
    if (phase === 'ready' && (fileId || cloud)) return chatClipResultCard(plan, fileId, cloud);
    return null;
  }, [phase, job, fileId, cloud, plan]);

  return { phase, card, message, hasJob: !!job?.jobId, create, recheck, saveToDrive, drive };
}
