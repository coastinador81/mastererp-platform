import { useEffect, useState } from 'react';
import { api, errorMessage } from '@/shared/api/client';
import { useNavigate, useParams } from 'react-router';
import { ErpConnectionCard } from '../erp/components/ErpConnectionCard';
import { useMastererp } from '../erp/hooks/useMastererp';
import Orders from '../../../../../2.3-ecommerce/2.3.1-orders/src/Orders.jsx';

const BASE = '/espacio/ecommerce/pedidos';
const READ = 'operations.orders.read';
const orderHref = (id: string) => `${BASE}/${encodeURIComponent(id)}`;

async function request(url: string, options: RequestInit) {
  if (options.method && options.method !== 'GET') throw new Error('Esta vista solo permite consultar pedidos.');
  try {
    return await api.get(url, { headers: Object.fromEntries(new Headers(options.headers).entries()) });
  } catch (error) {
    throw new Error(errorMessage(error), { cause: error });
  }
}

export function OrdersWorkspace() {
  const { orderId } = useParams();
  const navigate = useNavigate();
  const { status, check, context, tenant, company } = useMastererp();

  const [checked, setChecked] = useState(false);
  useEffect(() => {
    let active = true;
    void check().then(() => { if (active) setChecked(true); });
    return () => { active = false; };
  }, [check]);

  const allowed = context?.modules.includes('digital_sales.ecommerce') && context.permissions.includes(READ);
  const ready = checked && status === 'connected' && allowed && tenant && company;

  return (
    <div className="ecommerce-orders-workspace">
      <ErpConnectionCard area="Pedidos" />
      {context && !allowed && <p role="status">Tu cuenta no tiene acceso a Pedidos en este espacio.</p>}
      {ready && <Orders
        key={JSON.stringify([tenant, company, orderId])}
        runtime={{ api: '/ecommerce', tenant, company, permissions: [READ], request }}
        navigation={{
          orderId,
          href: orderHref,
          open: (id: string) => { void navigate(orderHref(id)); },
          close: () => { void navigate(BASE); },
        }}
      />}
    </div>
  );
}
