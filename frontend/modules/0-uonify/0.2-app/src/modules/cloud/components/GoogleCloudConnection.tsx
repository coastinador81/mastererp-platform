import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api, errorMessage } from '@/shared/api/client';
import { useOwnedRequest } from '@/shared/hooks';
import { currentAccountEmail, UpdatedTerms } from '@/modules/auth';
import '../styles/connection.css';
import { GoogleAccountRule } from './GoogleAccountRule';
import { ProjectPreparation, type PreparationStage } from './ProjectPreparation';
import { useCloudWindow } from '../hooks/useCloudWindow';
import { SETUP, type PreparationResult } from '../hooks/useProjectPreparation';
import { CHECK_KEYS, CHECK_LABELS, CHECK_NAMES, authorizationExpired, projectOutcome, type ProjectChecks } from '../model/projectChecks';
import { PROJECT_READY, prepared, termsPending, underway, type Candidate, type PreparationOperation } from '../model/preparation';

interface Connection {
  status: 'disconnected' | 'connected' | 'reauthorize' | 'account_mismatch';
  email?: string;
  projectId?: string | null;
  projectName?: string | null;
  checks?: ProjectChecks | null;
}
interface State { connection: Connection; available: boolean; accessAllowed: boolean; preparationAllowed?: boolean }
const PROJECT = '/connections/google-cloud/project';
interface Project { id: string; name: string }
/** Lo que Google ha dicho del permiso en esta apertura: sin confirmar, preguntándolo, confirmado o sin respuesta. */
type Permission = 'unknown' | 'checking' | 'confirmed' | 'failed';
/** La respuesta de Google sobre el permiso es de la cuenta: sus tarjetas la comparten en vez de preguntar cada una. */
const permissionKey = (account: string) => ['google-cloud-permission', account];
/** Margen en el que una confirmación de Google sirve a otra tarjeta sin repetir la pregunta. */
const PERMISSION_FRESH_MS = 15_000;

interface Props {
  account: string;
  onBusyChange?: (busy: boolean) => void;
  /** El proyecto ha quedado comprobado y listo tras una acción del cliente; recibe la frase que lo dice. */
  onReady?: (message: string) => void;
  /** La tarjeta enseña un proyecto por preparar o preparándose. */
  onPreparing?: (stage: PreparationStage | null) => void;
  /** En la conversación la tarjeta va corta mientras prepara: sin la explicación larga ni los desplegables. */
  short?: boolean;
  /** Al abrir, confirma con Google que el permiso sigue vigente antes de darlo por bueno. */
  checkPermission?: boolean;
  /** El «conectado» guardado aún no vale: se está confirmando con Google o Google no ha respondido. */
  onUnconfirmed?: (reason: 'checking' | 'failed' | null) => void;
  /**
   * Uonify espera algo del cliente antes de seguir (condiciones actualizadas o datos de la cuenta): recibe el
   * título de lo que pide, o uno vacío mientras no hay ninguno vigente (p. ej., comprobando tras volver de Google).
   * Mientras tanto no hay duda sobre Google que contar, ni la conexión se da por buena.
   */
  onHeld?: (title: string | null) => void;
  /**
   * La tarjeta está a la vista. Recogida u oculta no empieza a preguntar a Google: confirma el permiso
   * cuando se ve. Una pregunta ya empezada termina aunque la tarjeta se recoja.
   */
  visible?: boolean;
}
export function GoogleCloudConnection(props: Props) {
  return <AccountGoogleCloudConnection key={props.account} {...props} />;
}

function AccountGoogleCloudConnection({ account, onBusyChange, onReady, onPreparing, short = false, checkPermission = false, onUnconfirmed, onHeld, visible = true }: Props) {
  const owner = useOwnedRequest(account, currentAccountEmail);
  const cache = useQueryClient();
  const state = useQuery({ queryKey: ['google-cloud', account], queryFn: ({ signal }) => owner.read(inner => api.get<State>('/connections/google-cloud', { signal: inner }), signal), retry: false, staleTime: 0 });
  const [projects, setProjects] = useState<Project[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [selected, setSelected] = useState('');
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [confirmDisconnect, setConfirmDisconnect] = useState(false);
  // Lo comprobado antes deja de valer hasta que Google lo confirma de nuevo.
  const [unconfirmed, setUnconfirmed] = useState(false);
  const [verifying, setVerifying] = useState(false);
  // La vuelta de la ventana de Google sigue en curso: refresca la conexión y comprueba el proyecto.
  const [completing, setCompleting] = useState(false);
  // Con `checkPermission`, el «conectado» guardado no vale hasta que Google confirma el permiso.
  const [permission, setPermission] = useState<Permission>(checkPermission ? 'unknown' : 'confirmed');
  // Proyecto consultado que aún no está preparado. Uony sigue con el anterior hasta que termine bien.
  const [candidate, setCandidate] = useState<Candidate | null>(null);
  const [started, setStarted] = useState<PreparationOperation | null>(null);
  const [preparing, setPreparing] = useState(false);
  // Al abrir se mira una sola vez si el cliente dejó en marcha la preparación de otro proyecto.
  const [resumed, setResumed] = useState(false);
  // Rechazo del servidor por condiciones de Uonify pendientes: dice qué documentos han cambiado.
  const [refused, setRefused] = useState<unknown>();
  // Título de lo que Uonify pide mientras tanto; lo da el propio bloque, que sabe qué enseña.
  const [heldTitle, setHeldTitle] = useState('');
  const feedback = useRef<HTMLParagraphElement>(null);
  const terms = useRef<HTMLDivElement>(null);
  /** Google acaba de responder con el permiso vigente: las demás tarjetas de la cuenta no repiten la pregunta. */
  const confirm = () => { cache.setQueryData(permissionKey(account), true); setPermission('confirmed'); };
  type Task = NonNullable<ReturnType<typeof owner.begin>>;
  /** El rechazo es de Uonify, no de Google ni un fallo: la tarjeta pide aceptar sus condiciones. */
  const refuse = (error: unknown) => { if (termsPending(error)) setRefused(error); return termsPending(error); };
  /** Un permiso caducado no se reintenta: la tarjeta pasa a pedir la autorización. */
  const fail = async (task: Task, error: unknown) => {
    if (!task.valid() || refuse(error)) return;
    if (authorizationExpired(error)) {
      const fresh = await state.refetch();
      if (!task.valid() || fresh.data?.connection.status === 'reauthorize') return;
    }
    setMessage(errorMessage(error));
  };
  const run = async (action: (task: Task) => Promise<void>) => {
    if (busy) return;
    const task = owner.begin(); if (!task) return;
    setBusy(true); setMessage('');
    try { await action(task); } catch (error) { await fail(task, error); }
    finally { if (task.valid()) setBusy(false); task.finish(); }
  };
  const settle = (connection: Connection | undefined) => {
    const outcome = projectOutcome(connection?.status === 'connected' ? connection.checks : null);
    setUnconfirmed(false); setMessage(outcome.message);
    if (connection?.status === 'connected') confirm();
    if (outcome.ready) onReady?.(outcome.message);
    return outcome.ready;
  };
  const closeList = () => { setProjects([]); setLoaded(false); };
  /** Respuesta de una preparación. «Listo» solo cuando Uony ya trabaja con ese proyecto. */
  const follow = (operation: PreparationOperation | null, next: Connection, chosen: Candidate) => {
    cache.setQueryData<State>(['google-cloud', account], old => old && { ...old, connection: next });
    if (!prepared(operation)) {
      if (operation) { setCandidate({ ...chosen, prepared: false }); setStarted(operation); }
      return;
    }
    setCandidate(null); setStarted(null); closeList(); setUnconfirmed(false);
    if (next.status !== 'connected' || next.projectId !== operation?.projectId || !next.checks?.ready) { setMessage(errorMessage(null)); return; }
    confirm(); setMessage(PROJECT_READY); onReady?.(PROJECT_READY);
  };
  /** Lo que Google dice del proyecto consultado. Consultarlo no cambia el proyecto con el que trabaja Uony. */
  const choose = async (task: Task, chosen: Candidate) => {
    const fresh = await state.refetch({ throwOnError: true }); task.check();
    const current = fresh.data?.connection;
    setCandidate(null); setStarted(null);
    if (current?.status !== 'connected') return;
    // Google acaba de responder con el permiso vigente.
    setUnconfirmed(false); confirm();
    if (!chosen.prepared) { setMessage(''); setCandidate(chosen); return; }
    if (current.projectId === chosen.projectId && current.checks?.ready) { settle(current); return; }
    // Ya está preparado: elegirlo lo convierte en el proyecto de Uony sin otra prueba de IA. Cada intento lleva un
    // identificador nuevo: repetir uno anterior solo releería aquella operación, sin activar nada.
    const result = await api.post<PreparationResult<Connection>>(SETUP, { requestId: crypto.randomUUID(), mode: 'existing', projectId: chosen.projectId, configurationApproved: true }, { signal: task.signal }); task.check();
    follow(result.operation, result.connection, chosen);
  };
  /** Comprueba el proyecto ya elegido, sin pedir que se vuelva a elegir. */
  const verify = async (task: Task, projectId: string) => {
    setVerifying(true); setUnconfirmed(true); setMessage('');
    try {
      const result = await api.put<{ candidate: Candidate }>(PROJECT, { projectId }, { signal: task.signal }); task.check();
      await choose(task, result.candidate);
    } catch (error) { await fail(task, error); }
    finally { if (task.valid()) setVerifying(false); }
  };
  const googleWindow = useCloudWindow(async mode => {
    const task = owner.begin(); if (!task) return;
    setCompleting(true);
    try {
      const refreshed = await state.refetch({ throwOnError: true }); task.check();
      setProjects([]); setLoaded(false); setSelected('');
      const next = refreshed.data;
      if (next?.connection.status !== 'connected' || !next.accessAllowed) return;
      if (mode === 'billing') {
        const result = await api.get<{ projects: Project[] }>('/connections/google-cloud/projects', { signal: task.signal }); task.check();
        // Google ha respondido con el permiso vigente.
        confirm(); setProjects(result.projects); setLoaded(true);
      } else {
        // Google acaba de renovar el permiso: ya no hay nada antiguo que confirmar al abrir.
        confirm();
        // Si estaba preparando otro proyecto, se vuelve a ese; si no, al que Uony ya utiliza.
        const projectId = candidate?.projectId ?? next.connection.projectId;
        if (projectId) await verify(task, projectId);
      }
    } catch (error) {
      if (!authorizationExpired(error) && !termsPending(error)) throw error;
      await fail(task, error);
    } finally { setCompleting(false); task.finish(); }
  });
  const usable = state.data?.connection.status === 'connected' && state.data.accessAllowed;
  // Quedan condiciones de Uonify por aceptar: el servidor no deja preguntar a Google, así que no se pregunta.
  const held = state.data?.preparationAllowed === false || refused !== undefined;
  // El servidor solo avanza una preparación mientras la tarjeta la consulta: si el cliente cerró la tarjeta con la de
  // otro proyecto en marcha, al abrirla se retoma y se sigue hasta «Listo». Una detenida espera a que él vuelva a elegirlo.
  const unfinished = useQuery({
    queryKey: ['project-preparation-open', account], enabled: !!usable && !held && permission === 'confirmed' && !resumed,
    retry: false, staleTime: 0, gcTime: 0, refetchOnWindowFocus: false,
    queryFn: ({ signal }) => owner.read(inner => api.get<PreparationResult<Connection>>(SETUP, { signal: inner }), signal),
  });
  if (!resumed && !unfinished.isPending) {
    setResumed(true);
    const found = unfinished.data?.operation;
    // Solo con la tarjeta en reposo: lo que el cliente esté haciendo ahora manda.
    const resting = !candidate && !loaded && !busy && !verifying && !completing && !googleWindow.pending;
    if (termsPending(unfinished.error)) setRefused(unfinished.error);
    else if (resting && found?.projectId && underway(found) && found.projectId !== state.data?.connection.projectId) {
      // Antes de leer el proyecto, el servidor lo nombra con su identificador: no se enseña.
      setCandidate({ projectId: found.projectId, projectName: found.projectName && found.projectName !== found.projectId ? found.projectName : 'Tu proyecto de Google', checks: null, prepared: false });
      setStarted(found);
    }
  }
  // Lo confirmado solo vale mientras la conexión siga vigente: si deja de estarlo, se vuelve a confirmar.
  if (checkPermission && !usable && permission !== 'unknown') setPermission('unknown');
  // Solo empieza a preguntar la tarjeta a la vista; la vuelta de la ventana ya trae su propia respuesta.
  if (visible && usable && !held && permission === 'unknown' && !googleWindow.pending && !completing) setPermission('checking');
  // Una confirmación anterior a que la conexión dejara de valer no sirve para la siguiente.
  const lapsed = !!state.data && !usable;
  useEffect(() => { if (lapsed) cache.removeQueries({ queryKey: permissionKey(account) }); }, [lapsed, cache, account]);
  const asking = usable && permission === 'checking';
  useEffect(() => {
    if (!asking) return;
    const task = owner.begin(); if (!task) return;
    let stale = false;
    const current = () => !stale && task.valid();
    // Una sola pregunta por cuenta: las tarjetas que coinciden la comparten y una confirmación reciente no se repite.
    void cache.fetchQuery({
      queryKey: permissionKey(account), retry: false, staleTime: PERMISSION_FRESH_MS,
      queryFn: ({ signal }) => api.get('/connections/google-cloud/projects', { signal: AbortSignal.any([signal, AbortSignal.timeout(60_000)]) }).then(() => true),
    }).then(
      () => { if (current()) setPermission('confirmed'); },
      async error => {
        if (!current()) return;
        if (authorizationExpired(error)) {
          // Permiso caducado: la tarjeta pasa a pedir la autorización. Las que preguntaban a la vez comparten el refresco.
          const fresh = await state.refetch({ cancelRefetch: false });
          if (!current() || fresh.data?.connection.status !== 'connected') return;
        }
        // El rechazo es de Uonify, no de Google: se vuelve a preguntar cuando se acepten sus condiciones.
        if (refuse(error)) { setPermission('unknown'); return; }
        // Google no ha respondido: nada se da por comprobado.
        setPermission('failed');
      },
    ).finally(task.finish);
    // La pregunta es compartida: quien deja de esperarla no la corta a las demás.
    return () => { stale = true; };
    // Sigue al estado compartido de la conexión: la tarjeta a la vista confirma cada vez que pasa a estar vigente
    // sin confirmar. Recogida u oculta no empieza a preguntar; si ya preguntaba, espera la respuesta.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [asking]);
  const holding = !!usable && held;
  // Con algo pendiente en Uonify no se ha preguntado a Google: ni se comprueba ni ha fallado. Lo cuenta `onHeld`.
  const doubt = !usable || held || permission === 'confirmed' ? null : permission === 'failed' ? 'failed' : permission === 'checking' || visible ? 'checking' : null;
  // Antes de pintar: la cabecera no enseña «Conectado» ni un instante mientras se pregunta.
  useLayoutEffect(() => { onUnconfirmed?.(doubt); }, [doubt, onUnconfirmed]);
  // El título vale mientras su bloque está a la vista. Al aceptar, al dejar de esperar o cuando una comprobación o la
  // ventana de Google ocupan su sitio se borra, y el bloque lo vuelve a dar al reaparecer: nunca queda uno viejo.
  const asked = holding && !verifying && !googleWindow.pending;
  if (!asked && heldTitle) setHeldTitle('');
  // Mientras Uonify espera algo, la cabecera lo sabe aunque todavía no haya título: así no dice «Conectado».
  const waiting = holding ? heldTitle : null;
  useLayoutEffect(() => { onHeld?.(waiting); }, [waiting, onHeld]);
  useLayoutEffect(() => () => onHeld?.(null), [onHeld]);
  // Ocupada también mientras comprueba el proyecto o termina la vuelta de Google: no se retira a medias.
  const working = busy || verifying || completing || preparing;
  useEffect(() => { onBusyChange?.(working || !!googleWindow.pending); }, [working, googleWindow.pending, onBusyChange]);
  // El resultado se lee sin buscarlo, también cuando la tarjeta tiene desplazamiento propio.
  useEffect(() => { if (message) feedback.current?.scrollIntoView?.({ block: 'nearest' }); }, [message]);
  useEffect(() => () => onBusyChange?.(false), [onBusyChange]);
  // Las condiciones sustituyen a lo que hubiera: su título queda a la vista aunque la tarjeta tenga desplazamiento propio.
  useEffect(() => { if (holding) terms.current?.querySelector('header')?.scrollIntoView?.({ block: 'nearest' }); }, [holding]);
  if (state.isPending) return <p role="status">Recuperando tus herramientas…</p>;
  if (state.isError) return <section className="cld-connect"><p>No hemos podido recuperar tu conexión con Google.</p><button className="uon-onboard-back" onClick={() => void state.refetch()}>Reintentar</button></section>;
  const { connection, accessAllowed, available } = state.data;
  const load = () => run(async task => {
    const result = await api.get<{ projects: Project[] }>('/connections/google-cloud/projects', { signal: task.signal }); task.check();
    // Google ha respondido con el permiso vigente.
    confirm(); setProjects(result.projects); setLoaded(true); setSelected(connection.projectId ?? '');
  });
  const save = () => run(async task => {
    const result = await api.put<{ candidate: Candidate }>(PROJECT, { projectId: selected }, { signal: task.signal }); task.check();
    await choose(task, result.candidate);
    closeList();
  });
  const recheck = () => run(task => verify(task, connection.projectId ?? ''));
  const disconnect = () => run(async task => {
    await api.delete('/connections/google-cloud', { signal: task.signal }); task.check();
    closeList(); setSelected(''); setConfirmDisconnect(false); setUnconfirmed(false); setCandidate(null); setStarted(null);
    await state.refetch({ throwOnError: true }); task.check();
    setMessage('Uonify ha eliminado esta conexión. Tu trabajo sigue guardado. Puedes retirar también el permiso desde tu cuenta de Google.');
  });
  /** Condiciones aceptadas: la tarjeta sigue sola desde donde estaba. Si el servidor aún no deja, lo dirá al releerlo. */
  const resume = () => {
    setRefused(undefined); setMessage('');
    cache.setQueryData<State>(['google-cloud', account], old => old && { ...old, preparationAllowed: true });
    if (permission === 'failed') setPermission('unknown');
    void state.refetch();
  };
  const returned = new URLSearchParams(window.location.search).get('cloud');
  const connected = connection.status === 'connected';
  const expired = connection.status === 'reauthorize';
  const probing = connected && accessAllowed && !held && (permission === 'unknown' || permission === 'checking');
  const unreachable = connected && accessAllowed && !held && permission === 'failed';
  // Solo se enseña como conectado y comprobado lo que Google acaba de confirmar con un permiso vigente.
  const trusted = connected && permission === 'confirmed';
  const checks = trusted && !unconfirmed ? connection.checks ?? null : null;
  const pending = !!connection.projectId && trusted && !checks?.ready;
  // Por preparar: el proyecto recién consultado o, sin consulta, el de Uony cuando lo guardado dice que le falta algo.
  const target = !trusted || loaded ? null : candidate
    ?? (connection.projectId && checks && !checks.ready ? { projectId: connection.projectId, projectName: connection.projectName || 'Tu proyecto de Google', checks, prepared: false } : null);
  const brief = short && (!!target || holding);
  const disabled = !!googleWindow.pending || busy || verifying || completing || probing || !accessAllowed;
  const empty = loaded && projects.length === 0;
  // El identificador solo se enseña cuando dos proyectos se llaman igual y hace falta para elegir.
  const names = projects.map(project => project.name);
  const label = (project: Project) => names.indexOf(project.name) === names.lastIndexOf(project.name) ? project.name : `${project.name} · ${project.id}`;
  return <section className="cld-connect" aria-label="Conexión con Google Cloud">
    {!expired && !brief && <p className="cld-intro">Conecta Google para preparar tus imágenes y contenido con Gemini y Vertex AI.</p>}
    {!expired && !brief && <GoogleAccountRule account={account} />}
    {!accessAllowed && <p role="status">Necesitas una prueba o suscripción vigente de Uonify para utilizar esta conexión.</p>}
    {returned && returned !== 'return' && !connected && <p role="status">{returned === 'account_mismatch' ? 'La cuenta elegida no coincide con tu sesión de Uonify. Autoriza la cuenta indicada arriba.' : 'La autorización no se ha completado. Puedes volver a conectar tu cuenta.'}</p>}
    <div className="cld-account-row">
      <span className="cld-step" aria-hidden="true">{trusted ? '✓' : expired || unreachable ? '!' : '1'}</span>
      <div><strong>{trusted ? 'Cuenta de Google conectada' : connected ? 'Cuenta de Google' : expired ? 'El permiso de Google ha caducado' : 'Conecta tu cuenta de Google'}</strong>
        <p>{connected ? connection.email : expired ? `Vuelve a autorizarlo con ${account}.${connection.projectName ? ` Tu proyecto «${connection.projectName}» se conserva.` : ''}` : account}</p></div>
      {trusted && <span className="cld-badge">Conectada</span>}
    </div>
    {verifying ? <div className="cld-window" role="region" aria-label="Comprobando tu proyecto">
      <h3>Comprobando tu proyecto</h3>
      <p role="status">Google ya está conectado. Compruebo {candidate?.projectName ?? connection.projectName ? `«${candidate?.projectName ?? connection.projectName}»` : 'tu proyecto'}; no tienes que volver a elegirlo.</p>
    </div> : googleWindow.pending ? <div className="cld-window" role="region" aria-label="Continuar con Google">
      <span className="cld-window-icon" aria-hidden="true">↗</span>
      <h3>Seguimos aquí, en Uonify</h3>
      <p role="status">{googleWindow.pending.mode === 'authorization' ? 'Completa la conexión en la ventana de Google. Al terminar, seguiremos automáticamente desde aquí.' : 'Completa la configuración en la ventana de Google. Cuando termines, comprobaremos tu cuenta.'}</p>
      <div className="cld-actions"><button className="uon-onboard-back" onClick={googleWindow.focus}>Ver ventana de Google</button>
      <button className="uon-profile-submit" onClick={() => void googleWindow.resume()}>{googleWindow.pending.mode === 'billing' ? 'Ya he terminado · comprobar cuenta' : 'He cerrado la ventana · reintentar'}</button></div>
    </div> : !connected ? <div className="cld-primary-action">
      <button className="uon-profile-submit" disabled={disabled || !available} onClick={() => void googleWindow.open('authorization')}>{expired ? 'Volver a autorizar Google' : 'Conectar Google Cloud'}</button>
      <small>Google se abrirá en una ventana. Tu progreso permanece aquí.</small>
    </div> : holding ? <div ref={terms} className="cld-project-card cld-terms" role="region" aria-label={heldTitle || undefined}>
      <header><span className="cld-step" aria-hidden="true">2</span><div><h3>{heldTitle}</h3></div></header>
      <UpdatedTerms refusal={refused} disabled={disabled} onAccepted={resume} onTitle={setHeldTitle} />
    </div> : target ? <ProjectPreparation<Connection> key={target.projectId} account={account} project={target} initial={started}
      current={connection.projectId && connection.projectId !== target.projectId ? connection.projectName || 'tu proyecto anterior' : null}
      disabled={disabled}
      onResult={(operation, next) => follow(operation, next, target)} onChange={() => { setCandidate(null); setStarted(null); void load(); }}
      onAuthorize={() => void googleWindow.open('authorization')} onRefused={refuse}
      onBusyChange={setPreparing} onStage={onPreparing} /> : <div className="cld-project-card">
      <header><span className="cld-step" aria-hidden="true">2</span><div><h3>{probing ? 'Comprobando tu conexión' : unreachable ? 'No he podido comprobar tu conexión' : checks?.ready ? 'Proyecto comprobado' : empty ? 'Prepara Google Cloud' : connection.projectId ? 'Revisa tu proyecto' : 'Elige tu proyecto'}</h3><p>{empty ? 'Todavía no encontramos un proyecto. Completa el alta en Google y después lo comprobaremos aquí.' : probing ? 'Confirmo con Google que el permiso sigue vigente.' : unreachable ? 'Google no ha respondido, así que no doy nada por comprobado. Tu cuenta y tu proyecto se conservan.' : connection.projectId ? 'Este proyecto se utilizará para los servicios de Google.' : 'Es el espacio de Google donde se gestionarán tus recursos y su consumo.'}</p></div></header>
      {connection.projectId && <p className="cld-project-name"><strong>{connection.projectName || 'Tu proyecto de Google'}</strong></p>}
      {checks && <dl className="cld-checks">{CHECK_KEYS.map(key => <div key={key}><dt>{CHECK_NAMES[key]}</dt><dd>{CHECK_LABELS[checks[key]]}</dd></div>)}</dl>}
      {loaded && projects.length > 0 && <><label className="cld-project-label" htmlFor="cld-project">Proyecto de Google Cloud</label>
        <select id="cld-project" value={selected} disabled={disabled} onChange={event => setSelected(event.target.value)}><option value="">Elige un proyecto</option>{projects.map(project => <option key={project.id} value={project.id}>{label(project)}</option>)}</select></>}
      <div className="cld-actions">
        {unreachable && !loaded ? <button className="uon-profile-submit" disabled={disabled} onClick={() => setPermission('unknown')}>Volver a comprobar</button> : empty ? <button className="uon-profile-submit" disabled={disabled} onClick={() => void googleWindow.open('billing', account)}>Configurar Google Cloud ↗</button> : loaded ? <button className="uon-profile-submit" disabled={disabled || !selected} onClick={() => void save()}>{busy ? 'Comprobando…' : 'Guardar y comprobar proyecto'}</button> : pending ? <button className="uon-profile-submit" disabled={disabled} onClick={() => void recheck()}>{busy ? 'Comprobando…' : 'Volver a comprobar'}</button> : <button className="uon-profile-submit" disabled={disabled} onClick={() => void load()}>{busy ? 'Consultando…' : connection.projectId ? 'Revisar proyectos' : 'Ver mis proyectos'}</button>}
        {loaded ? <button className="uon-onboard-back" disabled={disabled} onClick={() => void load()}>{busy ? 'Consultando…' : 'Actualizar proyectos'}</button>
          : pending && <button className="uon-onboard-back" disabled={disabled} onClick={() => void load()}>Cambiar de proyecto</button>}
      </div>
      {empty && <small>Se abre en una ventana de Google. Uonify seguirá abierta.</small>}
    </div>}
    {(message || googleWindow.message) && <p ref={feedback} className="cld-feedback" role="status">{message || googleWindow.message}</p>}
    {!brief && <details className="cld-details"><summary>Consumo y créditos de Google</summary>
      <p>Tu suscripción da acceso a Uonify. El consumo de Google se gestiona y factura en tu propia cuenta, según sus condiciones.</p>
      <p>Los créditos promocionales dependen de las condiciones y elegibilidad de Google. Conectar una cuenta no confirma su saldo ni garantiza generación gratuita.</p>
      <p>Los permisos, las condiciones y los datos de pago se gestionan directamente en Google.</p>
      <button className="uon-onboard-back" disabled={disabled} onClick={() => void googleWindow.open('billing', account)}>Revisar facturación y créditos ↗</button>
    </details>}
    {connected && !brief && <details className="cld-details"><summary>Gestionar la conexión</summary>
      {confirmDisconnect && <p>¿Desconectar Google de Uonify? Tu trabajo se conserva. Esto no cancela la facturación de Google.</p>}
      <button className="uon-onboard-back" disabled={disabled} onClick={() => confirmDisconnect ? void disconnect() : setConfirmDisconnect(true)}>{confirmDisconnect ? 'Confirmar desconexión' : 'Desconectar Google'}</button>
      {confirmDisconnect && <button className="uon-onboard-back" disabled={disabled} onClick={() => setConfirmDisconnect(false)}>Mantener conexión</button>}
    </details>}
  </section>;
}
