import { http } from 'msw';
import { HttpResponse, mock } from '@/shared/mocks/utils';

const space = { id: 'ecommerce-local-space', name: 'Espacio de prueba' };
const companies = [
  { id: 'ecommerce-local-company', name: 'Tienda de prueba' },
  { id: 'ecommerce-local-other', name: 'Segunda tienda de prueba' },
];
let company = companies[0].id;

const connection = () => ({
  connection: {
    status: 'connected', spaces: [space], tenantId: space.id,
    companies, companyId: company, modules: ['digital_sales.ecommerce', 'erp.operations'],
    permissions: ['operations.orders.read', 'operations.preparation.read', 'operations.routes.read', 'operations.nodes.read'],
  },
  available: true,
  accessAllowed: true,
});

const date = new Date().toISOString();
const node = { id: 'local-node', code: 'DEMO-01', name: 'Sede de prueba', status: 'ACTIVE', branch_type: 'warehouse', country_code: 'ES', version: 1,
  accepts_orders: true, coverage_radius_km: 12, daily_capacity: 40,
  minimum_order: '10.00', delivery_fee: '2.00',
};
const products = [
  { id: 'local-item-1', product_name: 'Café en grano', quantity: 2, unit_price: '8.50', total: '17.00' },
];
const orders = ['PENDING', 'CONFIRMED', 'PREPARING', 'DELIVERED', 'CANCELLED'].map((status, index) => ({
  id: `local-order-${index + 1}`, number: `DEMO-${1001 + index}`, status,
  created_at: date, updated_at: date, version: 1, currency: 'EUR',
  subtotal: '17.00', delivery_fee: '2.00', total: '19.00', items: products,
  customer_snapshot: { name: ['Lucía Pérez', 'Martín Díaz', 'Eva López', 'Álex Ruiz', 'Sara Gil'][index], email: 'cliente@example.test' },
  branch_id: node.id, node_id: node.id, node_name: node.name, payment_snapshot: { method: 'cash', currency: 'EUR' },
}));

const route = {
  id: 'local-route', node_id: node.id, status: 'PLANNED', version: 1,
  date: date.slice(0, 10), created_at: date, stops: [{ order_id: orders[0].id, status: 'PENDING' }],
};

export const ecommercePreviewHandlers = [
  http.get(mock('/connections/erp'), () => HttpResponse.json(connection())),
  http.post(mock('/connections/erp/selection'), async ({ request }) => {
    const body = await request.json() as { companyId?: string };
    if (companies.some(item => item.id === body.companyId) && body.companyId) company = body.companyId;
    return HttpResponse.json(connection());
  }),
  http.get(mock('/ecommerce/v1/companies/:company/orders'), ({ params, request }) => {
    const query = new URL(request.url).searchParams;
    const items = params.company === companies[0].id ? orders.filter(order => (
      (!query.get('status') || order.status === query.get('status')) &&
      (!query.get('q') || JSON.stringify(order).toLowerCase().includes(query.get('q')!.toLowerCase()))
    )) : [];
    return HttpResponse.json({ items: query.get('sort') === 'oldest' ? [...items].reverse() : items });
  }),
  http.get(mock('/ecommerce/v1/companies/:company/orders/:orderId'), ({ params }) => {
    const order = params.company === companies[0].id && orders.find(item => item.id === params.orderId);
    return order ? HttpResponse.json(order) : HttpResponse.json({ message: 'Pedido de prueba no encontrado.' }, { status: 404 });
  }),
  http.get(mock('/ecommerce/v1/companies/:company/:collection'), ({ params }) => {
    const items = { nodes: [node], routes: [route], preparations: [{ order_id: orders[2].id, status: 'IN_PROGRESS', items: [{ line_id: products[0].id, status: 'PENDING' }] }] }[String(params.collection)];
    if (!items) return;
    const visible = params.company === companies[0].id ? items : [];
    return HttpResponse.json({ items: visible, total: visible.length, next_offset: null });
  }),
];
