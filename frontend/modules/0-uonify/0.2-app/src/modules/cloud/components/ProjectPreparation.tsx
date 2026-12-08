import { useEffect, useId, useLayoutEffect, useRef, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from '@/shared/api/client';
import { useOwnedRequest } from '@/shared/hooks';
import { currentAccountEmail } from '@/modules/auth';
import { useProjectPreparation } from '../hooks/useProjectPreparation';
import {
  MODEL_CONSENT, MODEL_RETRY_CONSENT, officialGooglePage, preparationCopy, preparationKind, preparationSteps,
  type Candidate, type PreparationOperation,
} from '../model/preparation';

interface BillingAccount { name: string; displayName: string; open: boolean }
export type PreparationStage = 'pending' | 'running';

interface Props<Connection> {
  account: string;
  /** Proyecto que se prepara. Uony no trabaja con él hasta que termina bien. */
  project: Candidate;
  /** Proyecto con el que Uony sigue trabajando mientras tanto, si es otro. */
  current: string | null;
  /** Preparación que el servidor ya ha devuelto para este proyecto. */
  initial?: PreparationOperation | null;
  /** La tarjeta está ocupada en otra cosa. */
  disabled: boolean;
  onResult: (operation: PreparationOperation, connection: Connection) => void;
  onChange: () => void;
  onAuthorize: () => void;
  /** El servidor pide aceptar antes condiciones de Uonify. */
  onRefused: (error: unknown) => void;
  onBusyChange?: (busy: boolean) => void;
  onStage?: (stage: PreparationStage | null) => void;
}

/**
 * «Preparar este proyecto»: los cuatro pasos, la autorización del coste de la prueba de IA y lo que
 * falta cuando la preparación se detiene. La casilla la marca siempre el cliente.
 */
export function ProjectPreparation<Connection>({ account, project, current, initial, disabled, onResult, onChange, onAuthorize, onRefused, onBusyChange, onStage }: Props<Connection>) {
  const owner = useOwnedRequest(account, currentAccountEmail);
  const preparation = useProjectPreparation<Connection>({ account, projectId: project.projectId, initial, onResult, onRefused });
  const { operation, busy, running, replaced } = preparation;
  const [consent, setConsent] = useState(false);
  const [billingAccountName, setBillingAccountName] = useState('');
  // Cada autorización vale para una prueba: tras cada respuesta del servidor, también si es un fallo, hay que volver a darla.
  const answered = preparation.answers;
  const [seen, setSeen] = useState({ operation, answered });
  if (seen.operation !== operation || seen.answered !== answered) { setSeen({ operation, answered }); setConsent(false); }
  const id = useId();
  const kind = preparationKind(operation, running, !!replaced);
  // El tope de preparaciones solo impide empezar otra; retomar la que ya existe no cuenta.
  const capped = preparation.limited && (!operation || kind === 'retry');
  const copy = preparationCopy(kind, operation, capped ? preparation.error : '', replaced);
  const steps = preparationSteps(project.checks, operation, running);
  const billingMissing = kind !== 'running' && kind !== 'replaced' && (operation ? kind === 'stopped' && operation.recovery?.kind === 'billing' : project.checks?.billing === 'missing');
  const billing = useQuery({
    queryKey: ['setup-billing-accounts', account], enabled: billingMissing, retry: false,
    queryFn: ({ signal }) => owner.read(inner => api.get<{ accounts: BillingAccount[] }>('/connections/google-cloud/billing-accounts', { signal: inner }), signal),
  });
  const accounts = billingMissing ? billing.data?.accounts.filter(item => item.open) ?? [] : [];
  const chosen = accounts.some(item => item.name === billingAccountName) ? billingAccountName : undefined;
  const stage: PreparationStage = kind === 'running' ? 'running' : 'pending';
  useLayoutEffect(() => { onStage?.(stage); }, [stage, onStage]);
  useLayoutEffect(() => () => onStage?.(null), [onStage]);
  useEffect(() => { onBusyChange?.(busy); }, [busy, onBusyChange]);
  useEffect(() => () => onBusyChange?.(false), [onBusyChange]);
  const off = disabled || busy || preparation.restoring;
  // El límite y la preparación más reciente se dicen arriba, en el título: quedan a la vista aunque la tarjeta tenga desplazamiento propio.
  const header = useRef<HTMLElement>(null);
  useEffect(() => { if (capped || replaced) header.current?.scrollIntoView?.({ block: 'nearest' }); }, [capped, replaced]);
  const prepare = () => void (operation ? preparation.resume({ consent, billingAccountName: chosen }) : preparation.start({ consent, billingAccountName: chosen }));
  // «Volver a intentar» nunca repite una prueba de IA: retoma la preparación o la revisa sin generar contenido.
  const again = operation?.canResume ? prepare : () => void preparation.diagnose();
  const link = kind === 'stopped' || kind === 'retry' ? operation?.recovery ?? null : null;
  // Lo que falta se arregla en la página oficial de Google, en otra pestaña: la tarjeta espera aquí como estaba.
  const page = officialGooglePage(link?.url);
  const name = current === project.projectName ? `${project.projectName} · ${project.projectId}` : project.projectName;
  return <div className="cld-project-card cld-preparation" role="region" aria-label="Preparar este proyecto" aria-busy={running}>
    <header ref={header}><span className="cld-step" aria-hidden="true">2</span><div><h3>{copy.title}</h3><p role="status">{copy.text}</p></div></header>
    <p className="cld-project-name"><strong>{name}</strong></p>
    <dl className="cld-checks">{steps.map(step => <div key={step.key}><dt>{step.name}</dt><dd data-tone={step.tone}>{step.state}</dd></div>)}</dl>
    {current && <p className="cld-preparation-note">Hasta que esté listo, Uony sigue trabajando con «{current}».</p>}
    {accounts.length > 0 && <><label className="cld-project-label" htmlFor={`${id}-billing`}>Facturación de Google</label>
      <select id={`${id}-billing`} value={chosen ?? ''} disabled={off} onChange={event => setBillingAccountName(event.target.value)}><option value="">Elige una cuenta</option>{accounts.map(item => <option key={item.name} value={item.name}>{item.displayName}</option>)}</select>
      {chosen && <p>Uony preparará la IA del proyecto con esta facturación.</p>}</>}
    {(kind === 'idle' || kind === 'retry') && <label className="cld-consent"><input type="checkbox" checked={consent} disabled={off || capped} onChange={event => setConsent(event.target.checked)} />{kind === 'retry' ? MODEL_RETRY_CONSENT : MODEL_CONSENT}</label>}
    {kind === 'running' && preparation.interrupted && <><p role="alert">La consulta se ha interrumpido. Tu preparación sigue guardada.</p>
      <div className="cld-actions"><button type="button" className="uon-profile-submit" disabled={off} onClick={preparation.check}>Consultar estado</button></div></>}
    {kind !== 'running' && <div className="cld-actions">
      {kind === 'idle' && <button type="button" className="uon-profile-submit" disabled={off || capped || !consent} onClick={prepare}>Preparar este proyecto</button>}
      {kind === 'retry' && <button type="button" className="uon-profile-submit" disabled={off || capped || !consent} onClick={() => void preparation.retryModel(consent)}>Autorizar una nueva prueba</button>}
      {link?.kind === 'authorization' ? <button type="button" className="uon-profile-submit" disabled={off} onClick={onAuthorize}>{link.label}</button>
        : link?.kind === 'diagnostics' ? <button type="button" className="uon-profile-submit" disabled={off || !operation?.canDiagnose} onClick={() => void preparation.diagnose()}>{link.label}</button>
          : <>
            {link && page && <a className={kind === 'stopped' ? 'uon-profile-submit' : 'uon-onboard-back'} href={page} target="_blank" rel="noopener noreferrer">{link.label} ↗</a>}
            {kind === 'stopped' && <button type="button" className="uon-onboard-back" disabled={off || !(operation?.canResume || operation?.canDiagnose)} onClick={again}>Volver a intentar</button>}
          </>}
      <button type="button" className="uon-onboard-back" disabled={off} onClick={onChange}>Cambiar de proyecto</button>
    </div>}
    {preparation.error && !capped && <p className="cld-feedback" role="alert">{preparation.error}</p>}
  </div>;
}
