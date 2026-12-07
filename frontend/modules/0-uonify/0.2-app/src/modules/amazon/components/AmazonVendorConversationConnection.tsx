import { useId, useRef, useState } from 'react';
import { Icon } from '@/shared/ui';
import { useAmazonVendorConnection } from '../hooks/useAmazonVendorConnection';
import { AMAZON_VENDOR_READY } from '../model/vendor';
import { AmazonVendorConnectionSettings } from './AmazonVendorConnectionSettings';
import '../styles/amazon-conversation.css';

interface Props { account: string }

/** Tarjeta hermana de la de Seller: mismos estilos, textos de proveedor y solo lectura. */
export function AmazonVendorConversationConnection(props: Props) {
  // Cambiar de identidad descarta permisos, mensajes y ventanas de la anterior.
  return <AccountConversationConnection key={props.account} {...props} />;
}

function AccountConversationConnection({ account }: Props) {
  const state = useAmazonVendorConnection(account);
  const [expanded, setExpanded] = useState(false);
  const [opened, setOpened] = useState(false);
  const [busy, setBusy] = useState(false);
  const [settled, setSettled] = useState(false);
  const toggleRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const id = useId();
  const connected = !state.isError && state.data?.connection.status === 'connected';
  const label = state.isPending ? 'Comprobando conexión' : state.isError ? 'No se pudo comprobar' : connected ? 'Conectado' : 'Sin conectar';
  const collapse = () => {
    setExpanded(false);
    requestAnimationFrame(() => toggleRef.current?.focus());
  };
  const toggle = () => {
    if (busy) return;
    if (expanded) collapse();
    else {
      setSettled(false);
      setOpened(true);
      setExpanded(true);
      requestAnimationFrame(() => panelRef.current?.focus());
    }
  };
  // Conectada: la tarjeta lo dice y se recoge para que la conversación siga.
  const settle = () => { setSettled(true); collapse(); };
  return <section className="amz-conversation-card" aria-label="Conexión con Amazon Vendor Central en esta conversación">
    <header className="amz-conversation-header">
      <span className="amz-conversation-logo"><img src="/assets/brands/amazon-logo.svg" alt="" width="40" height="40" /></span>
      <div className="amz-conversation-title"><h3>Amazon Vendor Central</h3><span className={`amz-conversation-state${connected ? ' is-connected' : ''}`} role="status">{label}</span></div>
      {expanded && <button ref={toggleRef} className="amz-conversation-close" aria-label="Cerrar configuración de Amazon Vendor Central" aria-expanded={expanded} aria-controls={id} disabled={busy} onClick={toggle}><Icon name="x" /></button>}
    </header>
    {!expanded && <>
      {settled && connected ? <p className="amz-conversation-ready" role="status">{AMAZON_VENDOR_READY}</p>
        : <p>{connected ? 'Tu cuenta de proveedor está conectada. Puedes gestionarla sin salir de este chat.' : 'Conecta tu cuenta de proveedor para consultar tu catálogo de Amazon. La conversación permanece aquí.'}</p>}
      <button ref={toggleRef} className="amz-conversation-primary" aria-expanded={expanded} aria-controls={id} onClick={toggle}>{connected ? 'Gestionar conexión' : 'Conectar Amazon Vendor'}</button>
    </>}
    {opened && <div id={id} ref={panelRef} className="amz-conversation-panel" tabIndex={-1} hidden={!expanded} onKeyDown={event => {
      if (event.key === 'Escape' && !busy) { event.stopPropagation(); toggle(); }
    }}>
      <AmazonVendorConnectionSettings account={account} placement="conversation" onBusyChange={setBusy} onConnected={settle} />
    </div>}
  </section>;
}
