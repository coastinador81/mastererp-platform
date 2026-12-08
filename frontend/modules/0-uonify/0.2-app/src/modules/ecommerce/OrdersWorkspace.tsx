import { useEffect, useState } from 'react';
import { api, errorMessage } from '@/shared/api/client';
import { Link, useMatch, useNavigate } from 'react-router';
import { ConversationDock, TopbarCenter, useWorkspaceUi } from '@/modules/workspace';
import { DrawerHeader } from '../erp/components/DrawerHeader';
import { RailIcon } from '../erp/components/RailIcon';
import { useFinanceDrawer } from '../erp/hooks/useFinanceDrawer';
import { Icon } from '@/shared/ui';
import { catalog, operations } from '../../../../../2.3-ecommerce/src/navigation.mjs';
import { ErpConnectionCard } from '../erp/components/ErpConnectionCard';
import { useMastererp } from '../erp/hooks/useMastererp';
import Orders from '../../../../../2.3-ecommerce/2.3.1-orders/src/Orders.jsx';

import '../catalog/styles/workbench.css';
import '../catalog/styles/sheet.css';
import '../erp/styles/index.css';
import './orders-workspace.css';

const BASE = '/espacio/ecommerce/pedidos';
const DRAWER = 'ecommerce-drawer';
const READ = 'operations.orders.read';
const storeRoutes = new Set(['payments', 'delivery']);
const groups = [
  { title: 'Operaciones', icon: 'grid', items: operations.filter(([route]) => !storeRoutes.has(route)) },
  { title: 'Tiendas', icon: 'settings', items: operations.filter(([route]) => storeRoutes.has(route)) },
  { title: 'Catálogo', icon: 'package', items: catalog },
];
const icons: Record<string, string> = {
  summary: 'grid', order: 'file-text', document: 'file-text', route: 'globe',
  location: 'globe', invoice: 'file-text', package: 'package', quote: 'tag', supplier: 'box',
};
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
  const orders = useMatch(`${BASE}/:orderId?`);
  const orderId = orders?.params.orderId;
  const { isNavigationOpen } = useWorkspaceUi();
  const { drawer, narrow, workbenchRef, toggleRef, railMainRef, onRailClick, onToggleClick, collapseUnpinned } =
    useFinanceDrawer(orderId ?? 'none', Boolean(orderId), DRAWER, 'ecommerce');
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
    <>
      <TopbarCenter>
        {status === 'connected' && <span className="live-product-channel">Datos reales de Ecommerce</span>}
      </TopbarCenter>
      <section
        ref={workbenchRef}
        className={`product-workbench erp-workbench ecommerce-workbench${drawer.open ? ' is-catalog-open' : ''}${drawer.open && drawer.pinned ? ' is-catalog-pinned' : ''}`}
        aria-label="Ecommerce"
      >
        <div className="product-sidebar product-sidebar-left" data-product-sidebar="ecommerce">
          <div className="product-sidebar-control">
            <button ref={toggleRef} type="button" className="product-sidebar-toggle"
              aria-controls={DRAWER} aria-expanded={drawer.open}
              aria-label={drawer.pinned || (drawer.open && narrow) ? 'Replegar menú' : drawer.open ? 'Fijar menú' : 'Expandir y fijar menú'}
              onClick={event => onToggleClick(event.currentTarget)}>
              <RailIcon name="panel" />
            </button>
          </div>
          <aside className="product-edge product-edge-left" aria-label="Accesos de Ecommerce" inert={drawer.open}>
            <button ref={railMainRef} type="button" data-product-drawer="ecommerce"
              aria-label="Abrir menú de Ecommerce" aria-controls={DRAWER} aria-expanded={drawer.open}
              onClick={event => onRailClick(event.currentTarget)}>
              <img src="/assets/product-icons/ecommerce.png" alt="" width="20" height="20" />
            </button>
          </aside>
          <aside id={DRAWER} className="product-drawer product-catalog-drawer"
            aria-label="Menú de Ecommerce" inert={!drawer.open}>
            <DrawerHeader eyebrow="Ecommerce" title="Administración" navOpen={isNavigationOpen} />
            <div className="product-catalog-list erp-menu-scroll">
              <ErpConnectionCard contextOnly />
              <nav className="erp-menu" aria-label="Administración de Ecommerce">
                {groups.map((group, index) => (
                  <details key={group.title} className="erp-menu-group" open={index === 0 || undefined}>
                    <summary className="erp-menu-summary">
                      <Icon name={group.icon} />
                      <span>{group.title}</span>
                    </summary>
                    <ul className="erp-menu-list">
                      {group.items.map(([route, label, icon]) => (
                        <li key={route}>
                          {route === 'orders' ? (
                            <Link to={BASE} data-product-drawer="ecommerce"
                              className={`erp-menu-item${orders ? ' is-active' : ''}`}
                              aria-current={orders ? 'page' : undefined}>
                              <Icon name={icons[icon]} /> {label}
                            </Link>
                          ) : (
                            <span className="erp-menu-item is-disabled" aria-disabled="true">
                              <Icon name={icons[icon]} /> {label}<small>Pendiente</small>
                            </span>
                          )}
                        </li>
                      ))}
                    </ul>
                  </details>
                ))}
              </nav>
            </div>
          </aside>
        </div>
        <section className="product-center" aria-label={orders ? 'Pedidos' : undefined}
          onPointerDown={event => {
            if (!(event.target instanceof Element) || !event.target.closest('[data-product-drawer]')) collapseUnpinned();
          }}>
          {orders ? (
            <div className="ecommerce-orders-workspace">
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
          ) : (
            <div className="product-chat-anchor"><ConversationDock /></div>
          )}
        </section>
      </section>
    </>
  );
}
