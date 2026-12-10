import { useCallback, useEffect, useId, useState } from 'react';
import { api } from '@/shared/api/client';
import { Button } from '@/shared/ui';
import { trustedAuthUrl } from '@/modules/auth';

type LinkingStatus = 'idle' | 'google' | 'native' | 'ready' | 'applying' | 'uncertain' | 'linked' | 'failed' | 'cancelled' | 'expired';
interface Attempt {
  status: LinkingStatus;
  attemptId?: string;
  googleEmail?: string;
  mastererpEmail?: string;
  error?: string;
}
const BASE = '/connections/erp/identity-link';
const PROBLEMS: Record<string, string> = {
  wrong_google_account: 'Elige la misma cuenta Google con la que has entrado en Uonify.',
  native_account_required: 'Hay que volver a verificar la cuenta original de MasterERP.',
  no_erp_access: 'Esa cuenta no tiene un espacio MasterERP autorizado. No se le ha concedido acceso.',
  federated_profile_exists: 'Ya existe un perfil Google separado. Contacta con quien administra tu espacio; no se ha fusionado.',
  identity_changed: 'El vínculo no coincide con la cuenta original. Necesita revisión.',
  different_google_account: 'MasterERP ya tiene otra cuenta Google vinculada. Necesita revisión.',
};

/** Only mounted when the server admits this account to the explicit linking pilot. */
export function IdentityLinkCard({ service, onLinked }: { service: 'erp' | 'ecommerce'; onLinked: () => void }) {
  const uid = useId();
  const [attempt, setAttempt] = useState<Attempt | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const refresh = useCallback((signal?: AbortSignal) => api.get<Attempt>(BASE, { signal }), []);
  const received = useCallback((result: Attempt) => {
    setAttempt(result);
    setMessage(null);
  }, []);
  const failed = useCallback(() => {
    setMessage('No se pudo consultar la verificación. Vuelve a intentarlo.');
  }, []);
  useEffect(() => {
    const controller = new AbortController();
    const load = () => refresh(controller.signal).then(
      result => { if (!controller.signal.aborted) received(result); },
      () => { if (!controller.signal.aborted) failed(); },
    );
    void load();
    const returned = (event: PageTransitionEvent) => {
      if (event.persisted) { setBusy(false); void load(); }
    };
    window.addEventListener('pageshow', returned);
    return () => { controller.abort(); window.removeEventListener('pageshow', returned); };
  }, [refresh, received, failed]);

  const start = async () => {
    setBusy(true);
    setMessage(null);
    try {
      const response = await api.post<{ authUrl: string }>(BASE + '/start', { service });
      const url = trustedAuthUrl(response.authUrl, window.location.origin, 'google');
      if (!url || url.origin !== 'https://accounts.google.com') throw new Error('Invalid login destination');
      window.location.assign(url.href);
    } catch {
      setMessage('No se pudo iniciar la verificación. Vuelve a intentarlo.');
      setBusy(false);
    }
  };
  const update = async (action: 'confirm' | 'cancel') => {
    if (!attempt?.attemptId) return;
    setBusy(true);
    setMessage(null);
    try {
      const result = await api.post<Attempt>(BASE + '/' + action, { attemptId: attempt.attemptId });
      setAttempt(result);
      if (result.status === 'linked') onLinked();
    } catch {
      setMessage('No se pudo completar la operación. Comprueba su estado antes de volver a empezar.');
    } finally {
      setBusy(false);
    }
  };
  const phase = attempt?.status;
  const pending = phase === 'applying' || phase === 'uncertain';
  const canStart = attempt && !pending && phase !== 'ready' && phase !== 'linked';
  return <section aria-labelledby={`${uid}-title`}>
    <h4 id={`${uid}-title`}>Acceso unificado</h4>
    <p className="erp-connection-message">Verifica Google y tu cuenta original de MasterERP. Después podrás confirmar la vinculación. No cambia tus empresas ni permisos.</p>
    {message && <p role="alert">{message}</p>}
    {message && <Button type="button" size="sm" variant="outline" disabled={busy} onClick={() => void refresh().then(received, failed)}>Actualizar verificación</Button>}
    {!attempt && !message && <p role="status">Consultando verificación…</p>}
    {phase === 'ready' && <>
      <p>Google: {attempt?.googleEmail}</p>
      <p>MasterERP: {attempt?.mastererpEmail}</p>
      <p>Confirma que ambas cuentas son tuyas. Esta acción vincula sus identidades de acceso.</p>
      <Button type="button" size="sm" variant="primary" disabled={busy} onClick={() => void update('confirm')}>Confirmar vinculación</Button>
      <Button type="button" size="sm" variant="outline" disabled={busy} onClick={() => void update('cancel')}>Cancelar</Button>
    </>}
    {pending && <>
      <p role="status">La vinculación está pendiente de confirmación. Comprobaremos el resultado antes de repetirla.</p>
      <Button type="button" size="sm" variant="outline" disabled={busy} onClick={() => void update('confirm')}>Comprobar resultado</Button>
    </>}
    {phase === 'linked' && <p role="status">Las cuentas están vinculadas. El nuevo login se habilitará por separado.</p>}
    {phase === 'failed' && <p role="alert">{PROBLEMS[attempt?.error ?? ''] ?? 'La verificación no se completó. Puedes empezar de nuevo.'}</p>}
    {phase === 'expired' && <p role="status">La verificación ha caducado. Empieza de nuevo.</p>}
    {canStart && <Button type="button" size="sm" variant="outline" disabled={busy} onClick={() => void start()}>
      {busy ? 'Abriendo verificación…' : 'Verificar y vincular mis cuentas'}
    </Button>}
  </section>;
}
