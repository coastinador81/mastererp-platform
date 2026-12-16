import React, {useState} from 'react';
import {disconnectStripeConnection} from './api/stripeOnboarding.js';

const yesNo = value => value ? 'Habilitado' : 'Pendiente';
const setupLabel = value => value === 'CREATE_NEW' ? 'Creada desde NEXUS' : 'Cuenta Stripe existente';

export default function StripeConnectionPanel({connection, workspace, canManage, onChanged, ActionButton = 'button'}) {
  const [confirming, setConfirming] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const disconnect = async () => {
    if (submitting) return;
    setSubmitting(true); setError('');
    try {
      const result = await disconnectStripeConnection(workspace, connection.version);
      onChanged(result);
    } catch (reason) {
      setError(reason?.message || 'No se pudo desconectar Stripe. Intenta nuevamente.');
      setSubmitting(false);
    }
  };
  const updated = connection.updated_at
    ? new Intl.DateTimeFormat('es', {dateStyle: 'medium', timeStyle: 'short'}).format(new Date(connection.updated_at))
    : 'No disponible';
  return <section className="nexus-connection-detail" aria-labelledby="stripe-connection-title">
    <div className="nexus-connection-heading"><div><h3 id="stripe-connection-title">Cuenta conectada</h3>
      <p>Stripe •••• {connection.account_last4 || '—'}</p></div><span>Conectada</span></div>
    <dl>
      <div><dt>Vinculación</dt><dd>{setupLabel(connection.setup_mode)}</dd></div>
      <div><dt>Cobros</dt><dd>{yesNo(connection.charges_enabled)}</dd></div>
      <div><dt>Transferencias</dt><dd>{yesNo(connection.payouts_enabled)}</dd></div>
      <div><dt>Requisitos pendientes</dt><dd>{connection.requirements_due_count ?? 0}</dd></div>
      <div><dt>Última actualización</dt><dd>{updated}</dd></div>
    </dl>
    {canManage && !confirming ? <ActionButton type="button" className="nexus-danger-link"
      onClick={() => setConfirming(true)}>Desconectar Stripe</ActionButton> : null}
    {confirming ? <div className="nexus-disconnect-confirm" role="alertdialog" aria-labelledby="disconnect-title">
      <strong id="disconnect-title">¿Desconectar Stripe de esta empresa?</strong>
      <p>Se impedirán nuevos cobros desde MasterERP. La cuenta y su historial no se eliminarán de Stripe.</p>
      <div><ActionButton type="button" className="nexus-danger" disabled={submitting} onClick={disconnect}>
        {submitting ? 'Desconectando…' : 'Sí, desconectar'}</ActionButton>
      <ActionButton type="button" disabled={submitting} onClick={() => setConfirming(false)}>Cancelar</ActionButton></div>
    </div> : null}
    {error ? <p className="nexus-dialog-note is-error" role="alert">{error}</p> : null}
  </section>;
}
