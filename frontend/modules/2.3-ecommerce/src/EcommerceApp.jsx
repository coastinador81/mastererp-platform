import React, {useEffect, useMemo, useState} from 'react';
import {config, useWorkspace} from '../../../app-shell/src/session.jsx';
import Orders from '../2.3.1-orders/src/Orders.jsx';
import Preparation from '../../2.1-inventory/2.1.3-preparation/src/Preparation.jsx';
import Routes from '../../2.10-transport/2.10.5-routes/src/Routes.jsx';
import Nodes from '../../2.1-inventory/2.1.2-nodes/src/Nodes.jsx';
import Products from '../2.3.4-catalog/2.3.4.1-products/src/Products.jsx';
import Categories from '../2.3.4-catalog/2.3.4.2-categories/src/Categories.jsx';
import Attributes from '../2.3.4-catalog/2.3.4.3-attributes/src/Attributes.jsx';
import Brands from '../2.3.4-catalog/2.3.4.4-brands/src/Brands.jsx';
import Suppliers from '../2.3.4-catalog/2.3.4.5-suppliers/src/Suppliers.jsx';
import EcommercePurchaseOrders from '../2.3.7-purchases/src/EcommercePurchaseOrders.jsx';
import Inventory from '../../2.1-inventory/2.1.1-inventory/src/Inventory.jsx';
import PaymentConfiguration from '../2.3.2-stores/src/PaymentConfiguration.jsx';
import DeliveryConfiguration from '../2.3.2-stores/src/DeliveryConfiguration.jsx';
import OperationsNavigation from './OperationsNavigation.jsx';
import EcommerceSummary from './EcommerceSummary.jsx';
import {canOpenOperationsRoute, operationsModule} from './access.mjs';
import ApplicationShell from '../../../shared/ui/ApplicationShell.jsx';
import BcvRateBadge from './BcvRateBadge.jsx';
import {isVenezuelanCompany} from './bcv-rate.mjs';

const routeLabels = {
  summary: 'Resumen de Ecommerce',
  orders: 'Pedidos',
  payments: 'Configuración de tienda',
  delivery: 'Entrega por tienda',
  preparation: 'Preparacion',
  routes: 'Rutas',
  nodes: 'Nodos',
  products: 'Productos',
  categories: 'Categorias',
  attributes: 'Atributos',
  brands: 'Marcas',
  suppliers: 'Proveedores',
  'purchase-orders': 'Orden de compra',
  inventory: 'Inventario',
};
const routes = new Set(['summary','orders','payments','delivery','preparation','routes','nodes','products','categories','attributes','brands','suppliers','purchase-orders','inventory']);
const currentPath = () => {
  const value = window.location.hash.replace(/^#\/?/, '').split('?')[0];
  return routes.has(value.split('/')[0]) ? value : 'summary';
};

export default function EcommerceApp() {
  const workspace = useWorkspace();
  const [path, setPath] = useState(currentPath);
  const route = path.split('/')[0];

  useEffect(() => {
    const change = () => setPath(currentPath());
    window.addEventListener('hashchange', change);
    return () => window.removeEventListener('hashchange', change);
  }, []);

  const permissions = workspace.context?.permissions || [];
  const enabled = workspace.context?.modules.some(module => [operationsModule, 'erp.catalog', 'erp.transport'].includes(module));
  const runtime = useMemo(() => ({
    api: config.adminApiUrl,
    tenant: workspace.tenant,
    company: workspace.company,
    companyProfile: workspace.context?.companies?.find(company => company.id === workspace.company) || null,
    permissions,
    request: workspace.request,
    refresh: workspace.refresh,
  }), [workspace.tenant, workspace.company, workspace.context?.companies, permissions, workspace.request]);
  const showBcvRate = workspace.signedIn && isVenezuelanCompany(runtime.companyProfile);

  const navigate = value => { window.location.hash = `/${value}`; };
  const allowed = value => canOpenOperationsRoute(workspace.context, value);

  let content = null;
  if (!workspace.signedIn) content = <section className="ecommerce-welcome"><p className="eyebrow">E-COMMERCE</p><h1>Controla tus pedidos y operaciones.</h1><p>Gestiona tu tienda, catálogo y entregas desde un solo lugar.</p><button disabled={workspace.authenticating} onClick={workspace.startLogin}>{workspace.authenticating ? 'Iniciando sesión…' : 'Iniciar sesión'}</button></section>;
  else if (workspace.loading) content = <p role="status">Preparando tu espacio de trabajo…</p>;
  else if (!workspace.tenant) content = <div className="notice">Selecciona un espacio para continuar.</div>;
  else if (!workspace.company) content = <div className="notice">Selecciona una empresa para consultar sus operaciones.</div>;
  else if (!enabled) content = <div className="notice error">E-commerce no está habilitado para este espacio.</div>;
  else if (route === 'summary' && allowed('summary')) content = <EcommerceSummary context={workspace.context} runtime={runtime} navigate={navigate}/>;
  else if (route === 'orders' && allowed('orders')) content = <Orders key={path} runtime={runtime}/>;
  else if (route === 'payments' && allowed('payments')) content = <PaymentConfiguration key={path} runtime={runtime}/>;
  else if (route === 'delivery' && allowed('delivery')) content = <DeliveryConfiguration key={path} runtime={runtime}/>;
  else if (route === 'preparation' && allowed('preparation')) content = <Preparation key={path} runtime={runtime}/>;
  else if (route === 'routes' && allowed('routes')) content = <Routes key={path} runtime={runtime}/>;
  else if (route === 'nodes' && allowed('nodes')) content = <Nodes key={path} runtime={runtime}/>;
  else if (route === 'products' && allowed('products')) content = <Products key={path} runtime={runtime}/>;
  else if (route === 'categories' && allowed('categories')) content = <Categories key={path} runtime={runtime}/>;
  else if (route === 'attributes' && allowed('attributes')) content = <Attributes key={path} runtime={runtime}/>;
  else if (route === 'brands' && allowed('brands')) content = <Brands key={path} runtime={runtime}/>;
  else if (route === 'suppliers' && allowed('suppliers')) content = <Suppliers key={path} runtime={runtime}/>;
  else if (route === 'purchase-orders' && allowed('purchase-orders')) content = <EcommercePurchaseOrders key={path} runtime={runtime} path={path} navigate={navigate}/>;
  else if (route === 'inventory' && allowed('inventory')) content = <Inventory key={path} runtime={runtime}/>;
  else content = <div className="notice error">No tienes permiso para consultar esta capacidad.</div>;

  return (
    <ApplicationShell
      workspace={workspace}
      currentApp="ecommerce"
      brand="E-commerce"
      brandHref="#/summary"
      contextLabel={routeLabels[route]}
      contextKey={[workspace.signedIn, workspace.tenant, workspace.company].join(':')}
      navigation={<OperationsNavigation context={workspace.context} route={route} navigate={navigate} />}
      headerActions={<BcvRateBadge runtime={runtime} enabled={showBcvRate} />}
      environmentLabel="Uonify Commerce · Entorno de desarrollo"
      error={workspace.error}
    >
      {content}
    </ApplicationShell>
  );
}
