import { lazy, Suspense, useCallback, useEffect, useMemo, useState } from 'react';
import { api, ApiError, request as apiRequest, errorMessage } from '@/shared/api/client';
import { currentAccountEmail } from '@/modules/auth';
import { USE_MOCKS } from '@/shared/api/config';
import { Link, useLocation, useMatch, useNavigate } from 'react-router';
import { ConversationDock, TopbarCenter, useWorkspaceUi } from '@/modules/workspace';
import { DrawerHeader } from '../erp/components/DrawerHeader';
import { RailIcon } from '../erp/components/RailIcon';
import { useFinanceDrawer } from '../erp/hooks/useFinanceDrawer';
import { Icon } from '@/shared/ui';
import { canOpenOperationsRoute } from '../../../../../2.3-ecommerce/src/access.mjs';
import { catalog, operations, workspaceHref } from '../../../../../2.3-ecommerce/src/navigation.mjs';
import { CommerceNavigation } from '../../../../../../app-shell/src/CommerceDetailLinks.jsx';
import BcvRateBadge from '../../../../../2.3-ecommerce/src/BcvRateBadge.jsx';
import { isVenezuelanCompany } from '../../../../../2.3-ecommerce/src/bcv-rate.mjs';
import { ErpConnectionCard } from '../erp/components/ErpConnectionCard';
import { useMastererp } from '../erp/hooks/useMastererp';
import { useTranslation } from '@/shared/i18n';
import Summary from '../../../../../2.3-ecommerce/src/EcommerceSummary.jsx';
import Preparation from '../../../../../2.1-inventory/2.1.3-preparation/src/Preparation.jsx';
import Routes from '../../../../../2.10-transport/2.10.5-routes/src/Routes.jsx';
import Nodes from '../../../../../2.1-inventory/2.1.2-nodes/src/Nodes.jsx';
import '../../../../../2.3-ecommerce/src/operations.css';
import Orders from '../../../../../2.3-ecommerce/2.3.1-orders/src/Orders.jsx';

import '../catalog/styles/workbench.css';
import '../catalog/styles/sheet.css';
import '../erp/styles/index.css';
import './orders-workspace.css';
import { ECOMMERCE_ROOT as ROOT, ecommerceSections, ecommerceSectionPath, isCatalogSection } from './navigation';
import { StoresWorkspace } from './StoresWorkspace';
import { InventoryWorkspace } from './InventoryWorkspace';

import { workspaceCache } from './workspaceCache';

const CatalogWorkspace = lazy(() => import('./CatalogWorkspace').then(module => ({ default: module.CatalogWorkspace })));
const BASE = ecommerceSectionPath('orders');
const preview = import.meta.env.DEV && USE_MOCKS && import.meta.env.VITE_ECOMMERCE_PREVIEW === 'true';
const sections: Readonly<Record<string, string>> = ecommerceSections;
const screens = { preparacion: Preparation, rutas: Routes, nodos: Nodes, inventario: InventoryWorkspace };
const DRAWER = 'ecommerce-drawer';
const storeRoutes = new Set(['payments', 'delivery', 'translations']);
const groupTitleKeys: Record<string, string> = { Operaciones: 'operations', Tiendas: 'stores', 'Catálogo': 'catalog' };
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
  try {
    const headers = Object.fromEntries(new Headers(options.headers).entries());
    const signal = options.signal ?? undefined;
    if (!options.method || options.method === 'GET') return await api.get(url, { headers, signal });
    return await apiRequest(options.method, url, {
      headers,
      body: typeof options.body === 'string' ? JSON.parse(options.body) : undefined,
      signal,
    });
  } catch (error) {
    throw Object.assign(new Error(errorMessage(error), { cause: error }), {
      status: error instanceof ApiError ? error.status : undefined,
    });
  }
}

export function OrdersWorkspace() {
  const { t, locale } = useTranslation();
  const orders = useMatch(`${BASE}/:orderId?`);
  const orderId = orders?.params.orderId;
  const pathname = useLocation().pathname;
  const segments = pathname.slice(ROOT.length + 1).split('/');
  const section = segments[0] === 'catalogo' ? segments.slice(0, 2).join('/') : segments[0];
  const recordId = useMatch(ROOT + '/:section/:recordId')?.params.recordId ?? '';
  const Screen = screens[section as keyof typeof screens];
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

  const route = Object.keys(sections).find(key => sections[key] === section);
  const catalogSection = isCatalogSection(route) ? route : null;
  const storeSection = route === 'payments' || route === 'delivery' || route === 'translations' ? route : null;
  const allowed = Boolean(route && context?.modules.includes('digital_sales.ecommerce') && canOpenOperationsRoute(context, route));
  const account = currentAccountEmail();
  const connectedAccount = status === 'connected' || status === 'checking' ? account : null;
  const scope = JSON.stringify([tenant, company, context?.permissions, context?.modules]);
  const cache = useMemo(() => workspaceCache(connectedAccount, scope), [connectedAccount, scope]);
  const scopedRequest = useCallback(async (url: string, options: RequestInit) => {
      const headers = new Headers(options.headers);
      headers.set('X-Ecommerce-Company-Id', company);
      const scopedOptions = { ...options, headers };
      const reading = !options.method || options.method === 'GET';
      try {
        if (account && reading && options.cache !== 'no-store' && options.cache !== 'reload') {
          return await cache.read(url, scopedOptions, () => request(url, scopedOptions));
        }
        const result = await request(url, scopedOptions);
        if (!reading) cache.invalidate();
        return result;
      } catch (error) {
        if (error && typeof error === 'object' && 'status' in error && (error.status === 401 || error.status === 403)) {
          cache.invalidate();
        }
        throw error;
      }
  }, [company, account, cache]);
  const runtime = useMemo(() => ({
    api: '/ecommerce', tenant, company, orderHref, locale,
    request: scopedRequest,
    invalidateReads: () => cache.invalidate(),
    financePricingAvailable: context?.modules.includes('erp.finance') ?? false,
    companyProfile: context?.companies.find(item => item.id === company),
    permissions: preview ? (context?.permissions ?? []).filter(permission => permission.endsWith('.read')) : (context?.permissions ?? []),
  }), [tenant, company, context, cache, locale, scopedRequest]);
  const ready = checked && status === 'connected' && allowed && tenant && company;

  return (
    <>
      <TopbarCenter>
        {status === 'connected' && <span className="live-product-channel">{USE_MOCKS ? 'Vista local · Pedidos de prueba' : t('ecommerce.liveData')}</span>}
        <BcvRateBadge key={JSON.stringify([account, tenant, company])} runtime={runtime}
          enabled={Boolean(ready && isVenezuelanCompany(runtime.companyProfile))} />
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
              aria-label={drawer.pinned || (drawer.open && narrow) ? t('ecommerce.collapse') : drawer.open ? t('ecommerce.pin') : t('ecommerce.expand')}
              onClick={event => onToggleClick(event.currentTarget)}>
              <RailIcon name="panel" />
            </button>
          </div>
          <aside className="product-edge product-edge-left" aria-label={t('ecommerce.shortcuts')} inert={drawer.open}>
            <button ref={railMainRef} type="button" data-product-drawer="ecommerce"
              aria-label={t('ecommerce.openMenu')} aria-controls={DRAWER} aria-expanded={drawer.open}
              onClick={event => onRailClick(event.currentTarget)}>
              <img src="/assets/product-icons/ecommerce.png" alt="" width="20" height="20" />
            </button>
          </aside>
          <aside id={DRAWER} className="product-drawer product-catalog-drawer"
            aria-label={t('ecommerce.menu')} inert={!drawer.open}>
            <DrawerHeader eyebrow="Ecommerce" title={t('ecommerce.administration')} navOpen={isNavigationOpen} />
            <div className="product-catalog-list erp-menu-scroll">
              <ErpConnectionCard contextOnly />
              <nav className="erp-menu" aria-label="Administración de Ecommerce">
                {groups.map((group, index) => (
                  <details key={group.title} className="erp-menu-group" open={index === 0 || undefined}>
                    <summary className="erp-menu-summary">
                      <Icon name={group.icon} />
                      <span>{t('ecommerce.' + (groupTitleKeys[group.title] || group.title))}</span>
                    </summary>
                    <ul className="erp-menu-list">
                      {group.items.filter(([key]) => !sections[key] || !context || canOpenOperationsRoute(context, key)).map(([route, label, icon]) => (
                        <li key={route}>
                          {sections[route] ? (
                            <Link to={ROOT + '/' + sections[route]} data-product-drawer="ecommerce"
                              className={`erp-menu-item${section === sections[route] ? ' is-active' : ''}`}
                              aria-current={section === sections[route] ? 'page' : undefined}>
                              <Icon name={icons[icon]} /> {t('ecommerce.' + route) === 'ecommerce.' + route ? label : t('ecommerce.' + route)}
                            </Link>
                          ) : (
                            <span className="erp-menu-item is-disabled" aria-disabled="true">
                              <Icon name={icons[icon]} /> {t('ecommerce.' + route) === 'ecommerce.' + route ? label : t('ecommerce.' + route)}<small>{t('ecommerce.pending')}</small>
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
        <section className="product-center" aria-label={orders ? t('ecommerce.orders') : undefined}
          onPointerDown={event => {
            if (!(event.target instanceof Element) || !event.target.closest('[data-product-drawer]')) collapseUnpinned();
          }}>
          {orders || Screen || storeSection || catalogSection || section === 'resumen' ? (
            <div className="ecommerce-orders-workspace ecommerce-app" onClick={event => {
              if (event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
              const href = event.target instanceof Element ? event.target.closest('a')?.getAttribute('href') : null;
              if (href?.startsWith(ROOT + '/')) {
                event.preventDefault();
                void navigate(href);
                return;
              }
              const match = href?.match(/^#\/([a-z]+)(?:\/([^/]+)\/view)?$/);
              if (!match || !sections[match[1]]) return;
              event.preventDefault();
              void navigate(ROOT + '/' + sections[match[1]] + (match[2] ? '/' + match[2] : ''));
            }}>
              <CommerceNavigation href={workspaceHref}>
              {!checked || status === 'checking' ? (
                <p className="product-pim-loading" role="status">{t('ecommerce.loading')}</p>
              ) : !allowed ? (
                <p role="status">{context ? t('ecommerce.denied') : t('ecommerce.checkMenu')}</p>
              ) : !company ? (
                <p role="status">Selecciona una empresa en el menú de Ecommerce.</p>
              ) : null}
              {ready && orders && <Orders
                key={JSON.stringify([tenant, company, orderId])}
                runtime={runtime}
                navigation={{
                  orderId,
                  href: orderHref,
                  open: (id: string) => { void navigate(orderHref(id)); },
                  close: () => { void navigate(BASE); },
                }}
              />}
              {ready && context && section === 'resumen' && <Summary
                runtime={runtime} context={context} cache={account ? cache.summary : false}
                navigate={(route: string) => { if (sections[route]) void navigate(ROOT + '/' + sections[route]); }}
              />}
              {ready && catalogSection && (
                <Suspense fallback={<p className="product-pim-loading" role="status">Cargando catálogo…</p>}>
                  <CatalogWorkspace key={JSON.stringify([tenant, company, catalogSection])}
                    runtime={runtime} section={catalogSection} />
                </Suspense>
              )}
              {ready && storeSection && <StoresWorkspace key={JSON.stringify([tenant, company])}
                runtime={runtime} section={storeSection} />}
              {ready && Screen && <Screen key={JSON.stringify([tenant, company, recordId])} runtime={runtime} recordId={recordId} />}
              </CommerceNavigation>
            </div>
          ) : (
            <div className="product-chat-anchor"><ConversationDock /></div>
          )}
        </section>
      </section>
    </>
  );
}
