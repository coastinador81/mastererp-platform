import { useEffect, useId, useRef, useState } from 'react';
import { errorMessage } from '@/shared/api/client';
import { amazonVendorApi } from '../api/amazonVendorApi';
import { useAmazonVendorConnection } from '../hooks/useAmazonVendorConnection';
import { AMAZON_WINDOW_BUSY, useAmazonWindow, type AmazonConnectionPlacement, type AmazonWindowSource } from '../hooks/useAmazonWindow';
import { AmazonVendorListingTest } from './AmazonVendorListingTest';
import { AmazonVendorOperations } from './AmazonVendorOperations';
import { AMAZON_VENDOR_UNAVAILABLE, amazonVendorFlowError, amazonVendorReady, connectedSince } from '../model/vendor';

interface Props {
  account: string;
  placement?: AmazonConnectionPlacement;
  onBusyChange?: (busy: boolean) => void;
  /** La cuenta de proveedor acaba de quedar conectada. */
  onConnected?: () => void;
}

const VENDOR: AmazonWindowSource = {
  start: () => amazonVendorApi.start(), flow: id => amazonVendorApi.flow(id), cancel: id => amazonVendorApi.cancel(id), flowError: amazonVendorFlowError,
};

/** Permisos de Amazon Vendor Central: solo lectura del catálogo, con la misma ventana que Seller. */
export function AmazonVendorConnectionSettings(props: Props) {
  return <AccountConnectionSettings key={props.account} {...props} />;
}

function AccountConnectionSettings({ account, placement = 'nexus', onBusyChange, onConnected }: Props) {
  const state = useAmazonVendorConnection(account);
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const resultFocus = useRef<HTMLParagraphElement>(null);
  const wasPending = useRef(false);
  const lifetime = useRef({ mounted: true, generation: 0 });
  const disconnecting = useRef(false);
  const busyNote = useId();
  useEffect(() => {
    const current = lifetime.current;
    current.mounted = true;
    return () => { current.mounted = false; current.generation += 1; };
  }, []);
  const isCurrent = (generation: number) => lifetime.current.mounted && lifetime.current.generation === generation;
  const destination = placement === 'conversation' ? 'esta conversación' : 'Nexus';
  const popup = useAmazonWindow(async () => {
    const generation = lifetime.current.generation;
    if (!isCurrent(generation)) return;
    const latest = await state.refetch({ throwOnError: true });
    if (!isCurrent(generation)) return;
    if (latest.data?.connection.status !== 'connected') throw new Error('No se ha confirmado la conexión con Amazon Vendor Central.');
    onConnected?.();
  }, state.data?.setup?.loginUri, placement, VENDOR);
  const pending = Boolean(popup.pending);
  useEffect(() => { onBusyChange?.(pending || busy); }, [pending, busy, onBusyChange]);
  useEffect(() => {
    if (wasPending.current && !pending) resultFocus.current?.focus();
    wasPending.current = pending;
  }, [pending]);
  const connected = state.data?.connection?.status === 'connected';
  const since = connectedSince(state.data?.connection?.connectedAt);
  const ready = amazonVendorReady(state.data);
  // La pregunta de desconexión solo vale para la conexión que había al hacerla.
  if (confirm && !connected) setConfirm(false);
  const waiting = popup.blocked && !pending;
  const disabled = !state.data?.accessAllowed || busy || waiting;
  // Mientras se confirma la desconexión no se repite el aviso de la conexión anterior.
  const result = message || (confirm ? '' : popup.message);
  const connect = async () => {
    if (disabled) return;
    setMessage(''); setConfirm(false);
    // Si el servidor no deja conectar, se explica aquí, sin abrir la ventana ni registrar solicitudes.
    if (!ready) { setMessage(AMAZON_VENDOR_UNAVAILABLE); return; }
    await popup.open();
  };
  const disconnect = async () => {
    if (disconnecting.current) return;
    const generation = lifetime.current.generation;
    disconnecting.current = true;
    setBusy(true); setMessage('');
    try {
      await amazonVendorApi.disconnect();
      // No consultar con la sesión nueva bajo la clave de la cuenta anterior.
      if (!isCurrent(generation)) return;
      const latest = await state.refetch({ throwOnError: true });
      if (!isCurrent(generation)) return;
      if (latest.data?.connection.status !== 'disconnected') throw new Error('No se ha confirmado la desconexión con Amazon Vendor Central. Comprueba su estado antes de volver a intentarlo.');
      setConfirm(false);
      setMessage('Amazon Vendor Central se ha desconectado de Uonify. Para retirar también el permiso, entra en Vendor Central › Gestionar aplicaciones.');
    } catch (error) { if (isCurrent(generation)) setMessage(errorMessage(error)); }
    finally {
      disconnecting.current = false;
      if (isCurrent(generation)) setBusy(false);
    }
  };
  return <section className={`nxs-connection-detail${placement === 'conversation' ? ' amz-conversation-settings' : ''}`} aria-label="Permisos de Amazon Vendor Central">
    {placement === 'nexus' && <p>Conecta tu cuenta de proveedor de Amazon con Uonify y consulta aquí el estado de la conexión.</p>}
    <div className="nxs-detail-account amz-detail-identity"><span>Cuenta de Uonify</span><strong>{account}</strong></div>
    {state.isPending ? <p role="status">Comprobando tu conexión con Amazon…</p> : state.isError ? <p role="alert">No podemos comprobar Amazon. <button className="nxs-text-button" onClick={() => void state.refetch()}>Reintentar</button></p> : <>
      {placement === 'nexus' && <div className="nxs-detail-status"><span>Estado</span><strong>{connected ? 'Conectado' : 'Sin conectar'}</strong></div>}
      {connected && since && <div className="nxs-detail-account amz-detail-identity"><span>Conectada desde</span><strong>{since}</strong></div>}
      <ConnectionPermissions placement={placement} connected={connected} />
      {!state.data.accessAllowed && <p>Necesitas una prueba o suscripción vigente de Uonify para conectar Amazon Vendor Central.</p>}
      {popup.pending ? <div className="nxs-detail-actions"><p role="status">Completa la autorización en la ventana de Amazon. Tu trabajo se conserva en {destination}; volverás aquí al terminar.</p><button className="nxs-primary" onClick={popup.focus}>Ver ventana de Amazon</button><button className="nxs-text-button" onClick={() => void popup.cancel()}>Cancelar conexión</button></div> : !connected ? <div className="nxs-detail-actions">
        {waiting && <p id={busyNote}>{AMAZON_WINDOW_BUSY}</p>}
        <button className="nxs-primary" disabled={disabled} aria-describedby={waiting ? busyNote : undefined} onClick={() => void connect()}>Conectar Amazon Vendor</button>
      </div> : <div className="nxs-detail-actions">
        {confirm && <p role="status">¿Desconectar Amazon Vendor Central de Uonify? Tu trabajo se conserva. Esta acción no retira el permiso en Vendor Central.</p>}
        <button className="nxs-text-button" disabled={busy} onClick={() => confirm ? void disconnect() : setConfirm(true)}>{busy ? 'Desconectando…' : confirm ? 'Confirmar desconexión' : 'Desconectar Amazon Vendor'}</button>
        {confirm && <button className="nxs-text-button" disabled={busy} onClick={() => setConfirm(false)}>Mantener conexión</button>}
      </div>}
      {placement === 'nexus' && connected && !popup.pending && <><AmazonVendorOperations /><AmazonVendorListingTest /></>}
      {!popup.pending && !confirm && <button className="nxs-text-button amz-check-connection" disabled={busy || state.isFetching} onClick={() => void state.refetch()}>{state.isFetching ? 'Comprobando…' : 'Comprobar conexión'}</button>}
    </>}
    {result && <p ref={resultFocus} tabIndex={-1} role="status">{result}</p>}
  </section>;
}

function ConnectionPermissions({ placement, connected }: { placement: AmazonConnectionPlacement; connected: boolean }) {
  const content = <>
    <h3>Permiso que autorizas</h3>
    <ul><li>Consultar el catálogo de los productos que vendes a Amazon como proveedor.</li></ul>
    <p>Es una conexión de solo lectura: Uonify no publica ni cambia nada en Amazon.</p>
  </>;
  return placement === 'nexus' ? content : <details className="amz-permission-details" open={!connected}>
    <summary>Permiso y uso de la conexión</summary>
    {content}
  </details>;
}
