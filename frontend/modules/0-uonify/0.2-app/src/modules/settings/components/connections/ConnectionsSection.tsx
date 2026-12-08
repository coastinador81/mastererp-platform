import { useState } from 'react';
import { Badge, Button } from '@/shared/ui';
import { useConnections, useMfa } from '../../hooks/queries';
import { useConnectionActions } from '../../hooks/useConnect';
import { LoadError, Loading, SettingsCard } from '../common';
import { AmazonCard } from './AmazonCard';
import { ChatGptCard } from './ChatGptCard';

/** Conexiones: plan de ChatGPT, Amazon Seller Central y Shopify. Nunca se guardan claves en el navegador. */
export function ConnectionsSection() {
  const connections = useConnections();
  const mfa = useMfa();
  const actions = useConnectionActions();
  // Shopify todavía no tiene conexión propia: su botón lo explica y no guarda nada.
  const [shopifyExplained, setShopifyExplained] = useState(false);

  if (connections.isPending || mfa.isPending) return <Loading />;
  if (connections.isError) return <LoadError error={connections.error} onRetry={() => void connections.refetch()} />;
  const data = connections.data;

  return (
    <div className="uset-stack">
      <ChatGptCard connection={data.chatgpt} actions={actions} />
      <AmazonCard connection={data.amazon} mfaEnabled={mfa.data?.enabled === true} actions={actions} />
      <SettingsCard
        title="Shopify"
        icon="uset-store"
        badge={<Badge>Sin conectar</Badge>}
        description="Sincroniza los productos y el stock de tu tienda Shopify."
        actions={<Button variant="primary" size="sm" onClick={() => setShopifyExplained(true)}>Conectar Shopify</Button>}
      >
        {shopifyExplained ? <p className="uset-card-sub" role="status">Shopify todavía no se puede conectar desde tu cuenta. Falta que Uonify termine de prepararlo; no tienes que hacer nada. Vuelve a intentarlo más adelante.</p> : null}
      </SettingsCard>
    </div>
  );
}
