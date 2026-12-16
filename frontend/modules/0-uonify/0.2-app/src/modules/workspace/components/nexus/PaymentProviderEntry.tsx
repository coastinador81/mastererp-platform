import { useMemo, useRef, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { currentAccountEmail } from '@/modules/auth';
import { Button } from '@/shared/ui';
import { ApiError } from '@/shared/api/client';
import { ErpConnectionCard, useMastererp } from '@/modules/erp';
import { request, errorMessage } from '@/shared/api/client';
import { ConnectorDialog } from '../../../../../../0.3-nexus/src/NexusCatalog.jsx';
import type { NexusConnector } from '../../../../../../0.3-nexus/src/model/nexusCatalog';

import { readStripeReturn, readStripeConnection, completeStripeOnboarding } from '../../../../../../0.3-nexus/src/api/stripeOnboarding';

const QUERY_LIFETIME = { staleTime: 5 * 60_000, gcTime: 30 * 60_000, refetchOnWindowFocus: false };
const retryRead = (attempt: number, error: Error) => attempt < 2 && (error instanceof TypeError || (error instanceof ApiError && [408, 502, 503, 504].includes(error.status)));

interface Props { connector: NexusConnector; canManage: boolean }

/** Shared provider panels; ERP credentials remain in the Uonify server. */
export function PaymentProviderEntry({ connector, canManage }: Props) {
  const { tenant, company, status } = useMastererp();
  const cache = useQueryClient();
  const account = currentAccountEmail();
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
  const eligibility = useQuery({ queryKey: ['nexus-providers', account, tenant, company], enabled: ready, ...QUERY_LIFETIME, retry: retryRead,
    queryFn: async () => {
      const value = await workspace.request(`/v1/companies/${company}/nexus/payment-providers`) as Record<string, unknown>;
      if (value?.schema_version !== 'payment-provider-eligibility-v1' || !Array.isArray(value.providers)) throw new Error('No se pudo validar la disponibilidad de proveedores.');
      return value;
    },
  });
  const connectionKey = ['nexus-stripe', account, tenant, company];
  const stripe = useQuery({ queryKey: connectionKey, enabled: ready && connector.id === 'payments-stripe', ...QUERY_LIFETIME, staleTime: returned ? 0 : QUERY_LIFETIME.staleTime, retry: returned ? false : retryRead,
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
  const paypalKey = ['nexus-paypal', account, tenant, company];
  const paypal = useQuery({ queryKey: paypalKey, enabled: ready && connector.id === 'payments-paypal', ...QUERY_LIFETIME, retry: retryRead,
    queryFn: async () => {
      const value = await workspace.request(`/v1/companies/${company}/nexus/payment-providers/paypal/connection`) as Record<string, unknown>;
      if (value?.schema_version !== 'payment-provider-connection-v1') throw new Error('No se pudo validar el estado de PayPal.');
      return value;
    },
  });
  if (status !== 'connected' || !tenant || !company) return <ErpConnectionCard />;
  if (!canManage) return <p role="status">Tu rol no permite administrar conexiones de pago.</p>;
  const connection = connector.id === 'payments-stripe' ? stripe : paypal;
  const failed = eligibility.isError || connection.isError;
  if (failed) return <section role="alert"><p>{errorMessage(eligibility.error || connection.error)}</p><Button onClick={() => { void eligibility.refetch(); void connection.refetch(); }}>Volver a intentar</Button></section>;
  if (eligibility.isPending || connection.isPending) return <p role="status">Consultando conexión y disponibilidad…</p>;
  return <div className="nxs-provider-panel">
    <div className="nxs-provider-toolbar"><span role="status">{eligibility.isFetching || connection.isFetching ? 'Actualizando conexión…' : 'Estado de la empresa seleccionada'}</span><Button variant="outline" size="sm" disabled={eligibility.isFetching || connection.isFetching} onClick={() => { void eligibility.refetch(); void connection.refetch(); }}>Actualizar</Button></div>
    <ConnectorDialog key={`${tenant}:${company}:${connector.id}`} embedded ActionButton={Button} item={connector}
    workspace={workspace} canManage={canManage} eligibility={{ status: 'READY', value: eligibility.data }}
    stripeConnection={stripe.data ?? null} onStripeConnectionChanged={value => cache.setQueryData(connectionKey, value)}
    paypalConnection={paypal.data} onPayPalConnectionChanged={value => cache.setQueryData(paypalKey, value)} />
  </div>;
}
