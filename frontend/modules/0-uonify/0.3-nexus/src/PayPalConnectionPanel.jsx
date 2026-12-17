import React, {useEffect, useRef, useState} from 'react';
import {paypalDestination, paypalRequest, paypalReturn} from './api/paypalOnboarding.js';

const labels = {CONNECTED: 'Cuenta verificada', ACTION_REQUIRED: 'Autorización pendiente',
  DISCONNECTED: 'Sin conexión', EXPIRED: 'Autorización vencida', ERROR: 'Requiere atención'};
export default function PayPalConnectionPanel({workspace, canManage, eligibility, connection: suppliedConnection, onChanged, ActionButton = 'button'}) {
  const managed = suppliedConnection !== undefined;
  const [localConnection, setLocalConnection] = useState(null), [busy, setBusy] = useState(!managed);
  const connection = managed ? suppliedConnection : localConnection;
  const setConnection = value => { if (managed) onChanged?.(value); else setLocalConnection(value); };
  const [consent, setConsent] = useState(false), [error, setError] = useState('');
  const [confirm, setConfirm] = useState(false);
  const alive = useRef(false), lock = useRef(false);
  useEffect(() => {
    alive.current = true;
    if (managed) return () => {alive.current = false;};
    paypalRequest(workspace, '/connection').then(value => {if (alive.current) setConnection(value);})
      .catch(() => {if (alive.current) setError('No pudimos consultar PayPal. Vuelve a abrir la conexión para reintentar.');})
      .finally(() => {if (alive.current) setBusy(false);});
    return () => {alive.current = false;};
  }, [managed]);
  const run = async action => {
    if (lock.current || !canManage) return;
    lock.current = true; setBusy(true); setError('');
    try {await action();} catch (reason) {
      if (alive.current) setError(reason?.code === 'provider_configuration_required'
        ? 'La aplicación PayPal sandbox todavía no está configurada en NEXUS.'
        : reason?.message || 'No se pudo completar la operación con PayPal.');
    } finally {lock.current = false; if (alive.current) setBusy(false);}
  };
  const verify = () => run(async () => {
    const returned = paypalReturn();
    if (returned && returned.company !== workspace.company) throw new Error('Selecciona la empresa con la que iniciaste PayPal.');
    const result = await paypalRequest(workspace, '/connection/verify', 'POST', returned ? {state: returned.state} : {});
    if (!alive.current) return;
    setConnection(result);
    if (returned) {
      const url = new URL(location.href);
      for (const key of ['paypal_state', 'paypal_company', 'merchantId', 'merchantIdInPayPal', 'permissionsGranted', 'consentStatus', 'accountStatus', 'isEmailConfirmed']) url.searchParams.delete(key);
      history.replaceState(null, '', (workspace.returnPath || url.pathname) + url.search + (workspace.returnPath ? '' : '#/payments'));
    }
  });
  const start = () => run(async () => {
    const result = await paypalRequest(workspace, '/onboarding', 'POST', {consent});
    if (!alive.current) return;
    if (result.status === 'CONNECTED') setConnection(result);
    else window.location.assign(paypalDestination(result));
  });
  const disconnect = () => run(async () => {
    const result = await paypalRequest(workspace, '/connection', 'DELETE', {version: connection.version});
    if (alive.current) {setConnection(result); setConfirm(false);}
  });
  return <section className="nexus-provider-setup" aria-busy={busy}>
    <h3>PayPal sandbox</h3><p role="status">{connection ? labels[connection.status] || 'Requiere revisión' : 'Consultando conexión…'}</p>
    <p>Los cobros llegan a la cuenta de tu empresa. Después de verificarla, habilita PayPal en cada tienda.</p>
    <dl className="nexus-connection-detail">
      <div><dt>País legal de la empresa</dt><dd>{eligibility?.country_code || 'No disponible'}</dd></div>
      <div><dt>Moneda base de la empresa</dt><dd>{eligibility?.currency_code || 'No disponible'}</dd></div>
      <div><dt>Monedas de cobro de esta integración</dt><dd>{eligibility?.providers?.find(provider => provider.provider_code === 'paypal')?.checkout_currencies?.join(', ') || 'Consulta no disponible'}</dd></div>
      <div><dt>Cobros</dt><dd>{connection?.status === 'CONNECTED' && connection.charges_enabled === true ? 'Habilitados' : 'Pendientes de verificación'}</dd></div>
      <div><dt>Métodos verificados</dt><dd>{connection?.status === 'CONNECTED' && connection.charges_enabled === true && connection.methods?.length ? connection.methods.map(method => method.label).join(', ') : 'Ninguno'}</dd></div>
    </dl>
    <p>La moneda de cada pedido se valida al cobrar. Conectar una cuenta no cambia la moneda de la empresa ni activa sus tiendas.</p>
    {connection?.account_last4 ? <p>Cuenta terminada en {connection.account_last4}</p> : null}
    {error ? <p className="nexus-dialog-note is-error" role="alert">{error}</p> : null}
    {canManage && connection ? <>
      {connection.status !== 'CONNECTED' ? <><label><input type="checkbox" checked={consent} disabled={busy} onChange={event => setConsent(event.target.checked)}/> Autorizo compartir con PayPal los datos necesarios para iniciar la vinculación de esta empresa.</label><ActionButton type="button" className="nexus-primary" disabled={busy || !consent} onClick={start}>Continuar en PayPal</ActionButton></> : null}
      {connection.status !== 'DISCONNECTED' ? <ActionButton type="button" disabled={busy} onClick={verify}>Verificar cuenta en PayPal</ActionButton> : null}
      {connection.version && connection.status !== 'DISCONNECTED' ? <ActionButton type="button" disabled={busy} onClick={() => setConfirm(true)}>Desconectar de Uonify</ActionButton> : null}
      {confirm ? <div><p>Se deshabilitará PayPal en las tiendas de esta empresa. Puedes revocar también el permiso desde tu cuenta PayPal.</p><ActionButton type="button" disabled={busy} onClick={disconnect}>Confirmar desconexión</ActionButton><ActionButton type="button" disabled={busy} onClick={() => setConfirm(false)}>Cancelar</ActionButton></div> : null}
    </> : null}
  </section>;
}
