import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { ApiError, errorMessage } from '@/shared/api/client';
import { amazonApi, type AmazonFlow, type AmazonFlowStatus } from '../api/amazonApi';
import { amazonFlowError, authorizationUrl } from '../model/authorization';

interface Pending { flowId?: string; started: number }
const TIMEOUT = 600_000;
export type AmazonConnectionPlacement = 'nexus' | 'conversation';
/** Llamadas y textos de error de una cuenta de Amazon: la ventana es la misma para Seller y Vendor. */
export interface AmazonWindowSource {
  start: (intentId?: string) => Promise<AmazonFlow>;
  flow: (id: string) => Promise<AmazonFlowStatus>;
  cancel: (id: string) => Promise<unknown>;
  flowError: (code?: string) => string;
}
const SELLER: AmazonWindowSource = {
  start: intentId => amazonApi.start(intentId), flow: id => amazonApi.flow(id), cancel: id => amazonApi.cancel(id), flowError: amazonFlowError,
};
export const AMAZON_WINDOW_BUSY = 'Tienes otra conexión de Amazon en curso. Termínala o cancélala antes de empezar esta.';

// Seller y Vendor comparten la ventana y la sesión de Amazon: iniciar una autorización cancela la otra en el servidor.
// Por eso, en la misma página, solo una tarjeta puede tener una autorización en curso.
let holder: symbol | null = null;
const watchers = new Set<() => void>();
const watch = (listener: () => void) => { watchers.add(listener); return () => { watchers.delete(listener); }; };
const hold = (owner: symbol | null) => { if (holder !== owner) { holder = owner; watchers.forEach(listener => listener()); } };

export function useAmazonWindow(onComplete: () => Promise<void>, loginUri?: string | null, placement: AmazonConnectionPlacement = 'nexus', source: AmazonWindowSource = SELLER) {
  const [pending, setPending] = useState<Pending | null>(null);
  const [message, setMessage] = useState('');
  const [self] = useState(() => Symbol('amazon-window'));
  /** Otra tarjeta de esta página tiene una autorización de Amazon en curso. */
  const blocked = useSyncExternalStore(watch, () => holder !== null && holder !== self);
  const popup = useRef<Window | null>(null);
  const active = useRef<Pending | null>(null);
  /** Inicio enviado al servidor que aún no ha terminado; si se canceló antes de arrancar, incluye cancelar el flujo que traiga. */
  const starting = useRef<Promise<void> | null>(null);
  const generation = useRef(0);
  const cancelling = useRef<number | null>(null);
  const mounted = useRef(true);
  const complete = useRef(onComplete);
  useEffect(() => { complete.current = onComplete; }, [onComplete]);
  const origin = useRef(source);
  useEffect(() => { origin.current = source; }, [source]);
  const destination = placement === 'conversation' ? 'esta conversación' : 'Nexus';

  const closePopup = () => {
    try { popup.current?.close(); } catch { /* Amazon puede aislar la ventana. */ }
    popup.current = null;
  };
  /**
   * Termina la autorización de esta tarjeta y deja libre la ventana para las demás. Con un inicio aún en curso
   * la ventana no se libera hasta que termina: su respuesta tardía anularía en el servidor el flujo de la otra tarjeta.
   */
  const release = useCallback(() => { active.current = null; if (!starting.current && holder === self) hold(null); }, [self]);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      generation.current += 1;
      closePopup();
      if (active.current?.flowId) void origin.current.cancel(active.current.flowId).catch(() => {});
      release();
    };
  }, [release]);

  useEffect(() => {
    if (!pending?.flowId) return;
    const flowId = pending.flowId;
    let disposed = false;
    let polling = false;
    let finished = false;
    let timer: ReturnType<typeof setTimeout>;
    const stop = (text: string) => {
      finished = true;
      release();
      closePopup();
      window.focus();
      setPending(null);
      setMessage(text);
    };
    const poll = async () => {
      if (disposed || polling || finished) return;
      clearTimeout(timer);
      polling = true;
      try {
        // El servidor es la única fuente de verdad, aunque llegue un mensaje de otra ventana.
        const result = await origin.current.flow(flowId);
        if (disposed || active.current?.flowId !== flowId) return;
        if (result.status === 'success') {
          finished = true;
          release();
          closePopup();
          window.focus();
          await complete.current();
          if (!disposed) { setPending(null); setMessage(`Amazon se ha conectado. Seguimos en ${destination}.`); }
          return;
        }
        if (result.status === 'error') { stop(origin.current.flowError(result.error)); return; }
        if (Date.now() - pending.started > TIMEOUT) {
          await origin.current.cancel(flowId);
          if (!disposed) stop(origin.current.flowError('expired'));
          return;
        }
        // Una ventana cerrada puede ser el aislamiento de Amazon: no equivale a fallo.
        if (popup.current?.closed) setMessage('La ventana de Amazon se ha cerrado. Seguimos comprobando el resultado; puedes cancelar y volver a intentarlo.');
      } catch (error) {
        if (disposed) return;
        if (finished) { setPending(null); setMessage('Amazon ha autorizado la conexión, pero no podemos actualizar su estado. Pulsa «Comprobar conexión».'); return; }
        if (error instanceof ApiError && [401, 403, 404, 410].includes(error.status)) {
          stop(`La autorización ha caducado o tu sesión ha cambiado. Vuelve a conectar desde ${destination}.`); return;
        }
        setMessage(errorMessage(error, 'No podemos comprobar Amazon ahora. Reintentaremos automáticamente.'));
      } finally { polling = false; }
      if (!disposed && !finished) timer = setTimeout(() => void poll(), 2000);
    };
    const wake = () => { void poll(); };
    window.addEventListener('focus', wake);
    timer = setTimeout(() => void poll(), 500);
    return () => { disposed = true; clearTimeout(timer); window.removeEventListener('focus', wake); };
  }, [pending, destination, release]);

  const open = async (intentId?: string) => {
    if (active.current) return false;
    if (holder !== null && holder !== self) { setMessage(AMAZON_WINDOW_BUSY); return false; }
    if (!loginUri) { setMessage('Amazon todavía no está disponible para conectar. Falta completar la configuración de Uonify.'); return false; }
    const width = Math.min(600, window.screen.availWidth || 600);
    const height = Math.min(760, window.screen.availHeight || 760);
    const left = Math.max(0, window.screenX + (window.outerWidth - width) / 2);
    const top = Math.max(0, window.screenY + (window.outerHeight - height) / 2);
    // La ventana se abre durante el clic, antes de esperar al backend.
    const child = window.open('about:blank', '_blank', `popup=yes,width=${width},height=${height},left=${left},top=${top},resizable=yes,scrollbars=yes`);
    if (!child) { setMessage('Tu navegador ha bloqueado la ventana de Amazon. Permite ventanas emergentes para Uonify y vuelve a pulsar el botón.'); return false; }
    popup.current = child;
    const operation = ++generation.current;
    active.current = { started: Date.now() };
    hold(self);
    setPending(active.current);
    setMessage('');
    try {
      child.opener = null;
      child.document.title = 'Conectando con Amazon · Uonify';
      child.document.body.textContent = `Abriendo Amazon… Tu trabajo permanece en ${destination}.`;
      child.focus();
      // Un inicio anterior de esta tarjeta, cancelado antes de arrancar, puede seguir en curso: este espera a que termine.
      while (starting.current) await starting.current;
      if (!mounted.current || generation.current !== operation) return false;
      const request = origin.current.start(intentId);
      // Si se cancela antes de que responda, su flujo se cancela al llegar y solo entonces queda libre la ventana.
      starting.current = request
        .then(late => (mounted.current && generation.current === operation ? undefined : origin.current.cancel(late.flowId)))
        .then(() => {}, () => {})
        .finally(() => { starting.current = null; if (!active.current && holder === self) hold(null); });
      const result = await request;
      if (!mounted.current || generation.current !== operation) return false;
      active.current = { flowId: result.flowId, started: Date.now() };
      const url = authorizationUrl(result, loginUri);
      child.location.replace(url);
      setPending(active.current);
      return true;
    } catch (error) {
      if (!mounted.current || generation.current !== operation) return false;
      if (active.current?.flowId) void origin.current.cancel(active.current.flowId).catch(() => {});
      release();
      closePopup();
      setPending(null);
      setMessage(errorMessage(error));
      return false;
    }
  };
  const cancel = async () => {
    if (!active.current || cancelling.current === generation.current) return false;
    const previous = active.current;
    const operation = generation.current;
    const flowId = previous.flowId;
    cancelling.current = operation;
    try {
      if (flowId) await origin.current.cancel(flowId);
      // Una respuesta antigua nunca debe cerrar una nueva ventana de autorización.
      if (!mounted.current || generation.current !== operation || active.current !== previous) return false;
      generation.current += 1;
      release();
      closePopup();
      window.focus();
      setPending(null);
      setMessage(`Conexión cancelada. Puedes volver a conectar Amazon desde ${destination}.`);
      return true;
    } catch (error) {
      if (mounted.current && generation.current === operation && active.current === previous) setMessage(errorMessage(error));
      return false;
    } finally { if (cancelling.current === operation) cancelling.current = null; }
  };
  return { pending, message, blocked, open, cancel, focus: () => { try { popup.current?.focus(); } catch { /* Ventana aislada. */ } } };
}
