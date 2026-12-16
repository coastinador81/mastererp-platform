import { useMemo, useRef, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { ErpConnectionCard, useMastererp } from '@/modules/erp';
import { request, errorMessage } from '@/shared/api/client';
import { ConnectorDialog } from '../../../../../../0.3-nexus/src/NexusCatalog.jsx';
import type { NexusConnector } from '../../../../../../0.3-nexus/src/model/nexusCatalog';

import { readStripeReturn, readStripeConnection, completeStripeOnboarding } from '../../../../../../0.3-nexus/src/api/stripeOnboarding';

interface Props { connector: NexusConnector; canManage: boolean }

/** Shared provider panels; ERP credentials remain in the Uonify server. */
export function PaymentProviderEntry({ connector, canManage }: Props) {
  const { tenant, company, status } = useMastererp();
  const cache = useQueryClient();
  const [returned] = useState(() => readStripeReturn(window.location, { replaceState: () => undefined }));
  const completionStarted = useRef(false);
  const workspace = useMemo(() => ({ tenant, company, returnPath: '/espacio/nexus',
    request: async (path: string, options: RequestInit = {}) => {
      const base = `/v1/companies/${encodeURIComponent(company)}/nexus/payment-providers`;
      if (path !== base && !path.startsWith(`${base}/`)) throw new Error('Ruta de proveedor no autorizada.');
      const headers = Object.fromEntries(new Headers(options.headers).entries());
      return request(options.method || 'GET', `/nexus${path}`, {
        headers: { ...headers, 'x-tenant-id': tenant }, signal: options.signal ?? undefined,
        body: typeof options.body === 'string' ? JSON.parse(options.body) : undefined,
      });
    },
  }), [tenant, company]);
  const ready = status === 'connected' && Boolean(tenant && company) && canManage;
  const eligibility = useQuery({ queryKey: ['nexus-providers', tenant, company], enabled: ready, retry: false,
    queryFn: async () => {
      const value = await workspace.request(`/v1/companies/${company}/nexus/payment-providers`) as Record<string, unknown>;
      if (value?.schema_version !== 'payment-provider-eligibility-v1' || !Array.isArray(value.providers)) throw new Error('No se pudo validar la disponibilidad de proveedores.');
      return value;
    },
  });
  const connectionKey = ['nexus-stripe', tenant, company];
  const stripe = useQuery({ queryKey: connectionKey, enabled: ready && connector.id === 'payments-stripe', retry: false,
    queryFn: async () => {
      if (returned && !completionStarted.current) {
        completionStarted.current = true;
        const clean = new URL(window.location.href);
        for (const field of ['state', 'code', 'error', 'stripe_flow']) clean.searchParams.delete(field);
        window.history.replaceState(window.history.state, '', clean.pathname + clean.search + clean.hash);
        const result = await completeStripeOnboarding(workspace, returned);
        const action = result.action as { type?: string; url?: string } | undefined;
        if (returned.flow === 'refresh' && action?.type === 'REDIRECT' && action.url) window.location.assign(action.url);
        return result;
      }
      const value = await readStripeConnection(workspace);
      if (value?.schema_version !== 'payment-provider-connection-v1') throw new Error('No se pudo validar el estado de Stripe.');
      return value;
    },
  });
  if (status !== 'connected' || !tenant || !company) return <ErpConnectionCard />;
  if (!canManage) return <p role="status">Tu rol no permite administrar conexiones de pago.</p>;
  const failed = eligibility.isError || (connector.id === 'payments-stripe' && stripe.isError);
  if (failed) return <section role="alert"><p>{errorMessage(eligibility.error || stripe.error)}</p><button onClick={() => { void eligibility.refetch(); if (connector.id === 'payments-stripe') void stripe.refetch(); }}>Volver a intentar</button></section>;
  if (eligibility.isPending || (connector.id === 'payments-stripe' && stripe.isPending)) return <p role="status">Consultando conexión y disponibilidad…</p>;
  return <ConnectorDialog key={`${tenant}:${company}:${connector.id}`} embedded item={connector}
    workspace={workspace} canManage={canManage} eligibility={{ status: 'READY', value: eligibility.data }}
    stripeConnection={stripe.data ?? null} onStripeConnectionChanged={value => cache.setQueryData(connectionKey, value)} />;
}
