import { useEffect, useRef, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api, errorMessage } from '@/shared/api/client';
import { useLatest, useOwnedRequest } from '@/shared/hooks';
import { currentAccountEmail } from '@/modules/auth';
import { NEWER_PREPARATION, deadEnd, prepared, preparationLimit, refusal, termsPending, underway, type PreparationOperation } from '../model/preparation';

export const SETUP = '/connections/google-cloud/setup';
/** Lo que responde el servidor: la preparación y la conexión, que sigue en el proyecto anterior hasta «Listo». */
export interface PreparationResult<Connection> { operation: PreparationOperation | null; connection: Connection }
interface Choice { consent: boolean; billingAccountName?: string }
interface Options<Connection> {
  account: string;
  /** Proyecto que enseña la tarjeta: solo se retoma una preparación guardada si es la suya. */
  projectId: string;
  /** Preparación que ya ha devuelto el servidor para este proyecto. */
  initial?: PreparationOperation | null;
  /** Cada respuesta del servidor, también las del seguimiento. */
  onResult: (operation: PreparationOperation, connection: Connection) => void;
  /** El servidor no deja seguir hasta aceptar condiciones de Uonify: no es un fallo de la preparación. */
  onRefused?: (error: unknown) => void;
}

/**
 * Preparación de un proyecto de Google desde la tarjeta («Preparar este proyecto»). Uony sigue con el
 * proyecto anterior hasta que la preparación termina bien: aquí nada cambia el proyecto activo.
 */
export function useProjectPreparation<Connection>({ account, projectId, initial = null, onResult, onRefused }: Options<Connection>) {
  type Result = PreparationResult<Connection>;
  const owner = useOwnedRequest(account, currentAccountEmail);
  const [stored, setOperation] = useState<PreparationOperation | null>(initial);
  // Una preparación sin salida no se enseña: la tarjeta ofrece empezar otra, con identificador y autorización nuevos.
  const operation = deadEnd(stored) ? null : stored;
  // Respuestas del servidor, también las fallidas: tras cada una la autorización del coste hay que volver a darla.
  const [answers, setAnswers] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [limited, setLimited] = useState(false);
  // Aviso de que el cliente empezó después otra preparación: la tarjeta lo dice en vez de ofrecerle empezar otra más.
  const [replaced, setReplaced] = useState('');
  const locked = useRef(false);
  const notify = useLatest(onResult);
  const refused = useLatest(onRefused);
  // Cada intento conserva su identificador: repetir el clic tras un corte no empieza otra preparación.
  const attempt = useRef<{ key: string; id: string } | null>(null);
  const idFor = (key: string) => {
    if (attempt.current?.key !== key) attempt.current = { key, id: crypto.randomUUID() };
    return attempt.current.id;
  };
  const accept = (result: Result) => {
    setAnswers(count => count + 1);
    setOperation(result.operation);
    // Una respuesta sin salida no se enseña como preparación, pero su motivo sí: repetir sin explicación no ayuda.
    if (deadEnd(result.operation)) setError(result.operation?.recovery?.message || result.operation?.message || '');
    if (result.operation) notify.current(result.operation, result.connection);
  };
  const run = async (request: (signal: AbortSignal) => Promise<Result>) => {
    if (locked.current) return;
    const task = owner.begin(); if (!task) return;
    locked.current = true; setBusy(true); setError(''); setLimited(false); setReplaced('');
    try {
      const result = await request(task.signal); task.check();
      attempt.current = null;
      accept(result);
    } catch (failure) {
      if (!task.valid()) return;
      setAnswers(count => count + 1);
      if (termsPending(failure)) refused.current?.(failure);
      else { setError(errorMessage(failure)); setLimited(preparationLimit(failure)); }
    } finally { locked.current = false; if (task.valid()) setBusy(false); task.finish(); }
  };
  const send = (body: Record<string, unknown>) => run(signal => api.post<Result>(SETUP, body, { signal }));

  // Al abrir se retoma lo guardado: la última preparación del cliente, si es la de este proyecto y no ha terminado.
  const saved = useQuery({
    queryKey: ['project-preparation-saved', account, projectId], enabled: !initial, retry: false, staleTime: 0, gcTime: 0, refetchOnWindowFocus: false,
    queryFn: ({ signal }) => owner.read(inner => api.get<Result>(SETUP, { signal: inner }), signal),
  });
  const [restored, setRestored] = useState(!!initial);
  if (!restored && !saved.isPending) {
    setRestored(true);
    const found = saved.data?.operation;
    if (!operation && found && found.projectId === projectId && !prepared(found)) setOperation(found);
  }

  const following = underway(operation);
  const progress = useQuery({
    queryKey: ['project-preparation', account, operation?.id], enabled: following && !busy, retry: false, refetchOnWindowFocus: false,
    refetchInterval: following ? () => Math.max(2000, (Date.parse(operation?.accessCheck?.nextCheckAt || '') || 0) - Date.now()) : false,
    queryFn: ({ signal }) => owner.read(async inner => {
      // Esta preparación ya no es la del cliente: no se toca. Si hay otra más reciente, se le dice; nunca se vuelve
      // en silencio a «Preparar este proyecto», donde podría empezar otra, con su coste, sin saberlo.
      const drop = (notice: string) => { setOperation(null); setReplaced(notice); return null; };
      let result = await api.get<Result>(SETUP, { signal: inner });
      if (result.operation?.id !== operation?.id) return drop(result.operation ? NEWER_PREPARATION : '');
      try {
        const access = result.operation?.accessCheck;
        if (result.operation?.canDiagnose && access?.status === 'waiting' && (!access.nextCheckAt || Date.parse(access.nextCheckAt) <= Date.now())) {
          // Solo relecturas gratuitas. Nunca convierte un rechazo anterior en otra prueba de IA.
          result = await api.post<Result>(`${SETUP}/${result.operation.id}/diagnostics`, {}, { signal: inner });
        }
        // Reanudar la misma preparación autorizada concilia primero; no crea otro intento ni repite una prueba incierta.
        if (result.operation?.status === 'preparing' && result.operation.canResume && !['pending', 'unknown', 'failed'].includes(result.operation.modelTest)) {
          result = await api.post<Result>(SETUP, { requestId: result.operation.id }, { signal: inner });
        }
      } catch (failure) {
        // El servidor lo dice con sus palabras: se enseñan tal cual.
        if (refusal(failure) === 'setup_project_changed') return drop(errorMessage(failure, NEWER_PREPARATION));
        throw failure;
      }
      if (!inner.aborted && currentAccountEmail() === account) accept(result);
      return result;
    }, signal),
  });

  // También las lecturas pueden toparse con condiciones pendientes: la tarjeta pide aceptarlas.
  const pending = [saved.error, progress.error].find(termsPending);
  useEffect(() => { if (pending) refused.current?.(pending); }, [pending, refused]);

  return {
    operation, busy, error, limited, answers, replaced,
    /** Se está preparando: una petición en curso o Google todavía trabajando. */
    running: busy || following,
    /** Todavía se está leyendo si había una preparación guardada para este proyecto. */
    restoring: !restored,
    interrupted: progress.isError && following,
    check: () => void progress.refetch(),
    /** Empieza la preparación del proyecto elegido. */
    start: ({ consent, billingAccountName }: Choice) => send({
      requestId: idFor(`start:${billingAccountName ?? ''}`), mode: 'existing', projectId, configurationApproved: true,
      modelTestConsent: consent, ...(billingAccountName ? { billingAccountName } : {}),
    }),
    /** Vuelve a intentar la misma preparación; con otra cuenta de facturación, la revisa sin perder el proyecto. */
    resume: ({ consent, billingAccountName }: Choice) => {
      if (!operation) return Promise.resolve();
      if (billingAccountName && operation.billingAccountName && billingAccountName !== operation.billingAccountName) {
        return send({ requestId: idFor(`revision:${operation.id}:${billingAccountName}`), revisionOf: operation.id, mode: 'existing',
          projectId: operation.projectId, billingAccountName, configurationApproved: true, modelTestConsent: consent });
      }
      return send({ requestId: operation.id, modelTestConsent: consent,
        ...(billingAccountName && !operation.billingAccountName ? { billingAccountName, configurationApproved: true } : {}) });
    },
    /** Otra prueba de IA, que puede costar: solo con la autorización expresa del cliente. */
    retryModel: (accepted: boolean) => !operation?.canRetryModel || !accepted ? Promise.resolve()
      : send({ requestId: idFor(`retry:${operation.id}`), retryOf: operation.id, acceptAdditionalModelCost: true, modelTestConsent: true }),
    /** Revisión gratuita de la conexión, sin generar contenido. */
    diagnose: () => !operation?.canDiagnose ? Promise.resolve()
      : run(signal => api.post<Result>(`${SETUP}/${operation.id}/diagnostics`, {}, { signal })),
  };
}
