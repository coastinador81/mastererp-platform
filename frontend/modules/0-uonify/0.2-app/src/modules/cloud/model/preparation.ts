import type { ProjectChecks } from './projectChecks';

/** Proyecto consultado al elegirlo en la lista. Consultarlo no lo convierte en el proyecto de Uony. */
export interface Candidate { projectId: string; projectName: string; checks: ProjectChecks | null; prepared: boolean }

/** Preparación de un proyecto en el servidor. Uony no cambia de proyecto hasta que termina bien. */
export interface PreparationOperation {
  id: string;
  status: 'preparing' | 'action_required' | 'ready' | 'unknown';
  step: string;
  projectId: string | null;
  projectName: string | null;
  message: string;
  canResume: boolean;
  modelTest: 'not_started' | 'pending' | 'passed' | 'failed' | 'unknown';
  modelTestConsent: boolean;
  billingAccountName: string | null;
  canRetryModel?: boolean;
  canDiagnose?: boolean;
  accessCheck?: { status: 'waiting' | 'blocked' | 'eligible' | 'unresolved'; nextCheckAt: string | null; message: string } | null;
  recovery?: { kind: 'billing' | 'api' | 'permissions' | 'model' | 'authorization' | 'retry_model' | 'diagnostics'; message: string; label: string; url: string | null } | null;
}

export const PROJECT_READY = 'Listo: tu proyecto está preparado para Uony. Ya puedes seguir.';
export const MODEL_CONSENT = 'Autorizo una prueba mínima de IA con Google. Puede consumir saldo o generar un coste en mi cuenta de Google.';
export const MODEL_RETRY_CONSENT = 'Autorizo otra prueba mínima de IA. Puede volver a consumir saldo o generar un coste en mi cuenta de Google.';
/** Lo que dice el servidor cuando el cliente empezó otra preparación después de esta (decisión del dueño, 08-12-2026). */
export const NEWER_PREPARATION = 'Empezaste otra preparación después de esta. Continúa con la más reciente.';

/** La preparación ha terminado bien: comprobaciones en verde y prueba de IA pasada. */
export const prepared = (operation: PreparationOperation | null | undefined): boolean =>
  operation?.status === 'ready' && operation.modelTest === 'passed';

/** La preparación sigue en marcha en el servidor, que solo avanza mientras la tarjeta la consulta. */
export const underway = (operation: PreparationOperation | null | undefined): boolean =>
  !!operation && (operation.status === 'preparing' || operation.accessCheck?.status === 'waiting');

/**
 * Preparación detenida sin salida: el servidor no deja retomarla, revisarla ni repetir la prueba, y tampoco pide
 * volver a autorizar. Pasa cuando se cortó en su primer paso (p. ej., con el permiso de Google caducado). No ha
 * llegado a hacer la prueba de IA, así que el cliente puede empezar otra, con una autorización nueva.
 */
export const deadEnd = (operation: PreparationOperation | null | undefined): boolean =>
  !!operation && !underway(operation) && operation.status !== 'ready' && operation.modelTest === 'not_started'
  && !operation.canResume && !operation.canDiagnose && !operation.canRetryModel && operation.recovery?.kind !== 'authorization';

export const STEP_KEYS = ['billing', 'vertex', 'permissions', 'model'] as const;
export type StepKey = typeof STEP_KEYS[number];
export const STEP_NAMES: Record<StepKey, string> = {
  billing: 'Facturación de Google', vertex: 'Vertex AI', permissions: 'Permisos de uso', model: 'Prueba de IA',
};
export interface PreparationStep { key: StepKey; name: string; state: string; tone: 'done' | 'active' | 'attention' | 'pending' }

/** Pasos que la preparación ya ha dejado atrás, según el paso en que está en el servidor. */
const PASSED: Record<string, number> = { billing: 0, services: 1, permissions: 2, model: 3, complete: 4 };
const STOPPED: Record<Exclude<StepKey, 'model'>, string> = { billing: 'Por configurar', vertex: 'Por activar', permissions: 'Por revisar' };

/**
 * Los cuatro pasos tal como se enseñan. Sin preparación en marcha salen de lo que Google ha dicho del
 * proyecto al consultarlo; con ella, del paso en que va: lo de después sigue pendiente.
 */
export function preparationSteps(checks: ProjectChecks | null | undefined, operation: PreparationOperation | null, running: boolean): PreparationStep[] {
  // Un paso anterior a los cuatro (el propio proyecto) no señala ninguno: todos siguen pendientes.
  const passed = operation ? prepared(operation) ? STEP_KEYS.length : PASSED[operation.step] ?? -1 : null;
  const done = (key: StepKey, index: number) => passed !== null ? index < passed : key !== 'model' && checks?.[key] === 'enabled';
  const current = passed === -1 && !running ? -1 : STEP_KEYS.findIndex((key, index) => !done(key, index));
  return STEP_KEYS.map((key, index) => {
    const step = (state: string, tone: PreparationStep['tone']): PreparationStep => ({ key, name: STEP_NAMES[key], state, tone });
    if (done(key, index)) return step('Comprobado', 'done');
    if (index !== current) return step('Pendiente', 'pending');
    if (running) return step(key === 'vertex' ? 'Activando…' : key === 'model' && operation?.accessCheck?.status === 'waiting' ? 'Esperando a Google' : 'Comprobando…', 'active');
    if (key === 'model') return operation && ['unknown', 'failed'].includes(operation.modelTest) ? step('Sin confirmar', 'attention') : step('Pendiente', 'pending');
    if (!operation && checks?.[key] !== 'missing') return step('Pendiente', 'pending');
    return step(STOPPED[key], 'attention');
  });
}

/**
 * En qué punto está la tarjeta: por preparar, preparando, con la prueba de IA sin confirmar, parada en un paso o
 * sustituida (`replaced`): el cliente empezó después otra preparación y esta ya no es la suya.
 */
export type PreparationKind = 'idle' | 'running' | 'retry' | 'stopped' | 'replaced';
export function preparationKind(operation: PreparationOperation | null, running: boolean, replaced = false): PreparationKind {
  if (running || operation?.status === 'preparing') return 'running';
  // Con otra preparación más reciente no se vuelve a «por preparar»: ofrecería otra, con su coste, sin que él lo sepa.
  if (!operation) return replaced ? 'replaced' : 'idle';
  // Solo falta la autorización del cliente para la prueba de IA: se pide igual que al empezar.
  if (operation.modelTest === 'not_started' && operation.step === 'model' && !operation.modelTestConsent
    && (!operation.accessCheck || operation.accessCheck.status === 'eligible')) return 'idle';
  if (operation.canRetryModel && ['unknown', 'failed'].includes(operation.modelTest)) return 'retry';
  return 'stopped';
}

const BILLING_MISSING = 'A este proyecto le falta una cuenta de facturación activa en Google. Lo demás se conserva.';
const UNFINISHED = 'No he podido terminar de preparar tu proyecto';

/**
 * Título y explicación de la tarjeta en cada punto. Con `limit` (lo que dice el servidor al rechazar otra
 * preparación por el tope), la tarjeta lo dice arriba en vez de ofrecer algo que ahora no puede hacer. Con
 * `replaced` (el aviso de que hay otra preparación más reciente), también arriba y con sus mismas palabras.
 */
export function preparationCopy(kind: PreparationKind, operation: PreparationOperation | null, limit = '', replaced = ''): { title: string; text: string } {
  if (limit) return { title: 'Límite alcanzado', text: limit };
  if (kind === 'replaced') return { title: UNFINISHED, text: replaced };
  if (kind === 'running') {
    return { title: 'Preparando tu proyecto', text: operation?.accessCheck?.status === 'waiting'
      ? 'Google está dando acceso a la IA de este proyecto. Puede tardar unos minutos; te aviso al terminar.'
      : 'Voy paso a paso. Puedes seguir en la conversación; te aviso al terminar.' };
  }
  if (kind === 'idle') return { title: 'Este proyecto aún no está listo para Uony', text: 'Puedo prepararlo desde aquí, sin salir de la conversación.' };
  if (kind === 'retry') {
    return { title: 'La prueba de IA no se ha confirmado', text: operation?.modelTest === 'failed' && operation.recovery?.message
      ? operation.recovery.message : 'Google no ha confirmado el resultado. No la repito por mi cuenta, porque puede tener coste.' };
  }
  const recovery = operation?.recovery;
  return { title: UNFINISHED, text: recovery?.kind === 'billing' ? BILLING_MISSING : recovery?.message || operation?.message || '' };
}

/** Código con el que el servidor ha rechazado una petición. */
export function refusal(error: unknown): unknown {
  const data = (error as { data?: unknown } | null)?.data as { error?: unknown } | null | undefined;
  return data && typeof data === 'object' ? data.error : undefined;
}

/** El servidor ha rechazado empezar otra preparación por el tope de cinco en 24 horas. */
export const preparationLimit = (error: unknown): boolean => refusal(error) === 'setup_limit';

/** Quedan condiciones de Uonify por aceptar: hasta entonces el servidor no deja preparar Google. */
export const termsPending = (error: unknown): boolean => refusal(error) === 'profile_required';

/** Solo se enlaza la consola oficial de Google; cualquier otra dirección se descarta. */
export function officialGooglePage(url: string | null | undefined): string | null {
  if (!url || !URL.canParse(url)) return null;
  const page = new URL(url);
  return page.origin === 'https://console.cloud.google.com' && !page.username && !page.password ? page.href : null;
}
