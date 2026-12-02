import { http, HttpResponse } from 'msw';
import { fail, latency, mock } from '@/shared/mocks/utils';
import type { CustomerControlPlane } from '../model/controlPlane';
import { currentMember, db, forbidden, unauthenticated } from './adminDb';
import { can } from '../model/permissions';

// Huella de ejemplo del manifiesto en forma corta: NO es un SHA-256 de 64 hex a propósito, para
// que los datos simulados no publiquen una huella con ese formato en el build (check-internal-ids,
// paso 2 de la arquitectura). La huella real la comprueba el servidor; la consola ya no la envía.
const MANIFEST_REF = '5f6d3d8929368d00';

function controlPlane(customerId: string): CustomerControlPlane {
  return {
    customerId,
    tenantId: '42fd1ef1-49f8-4d1e-8d5c-11bb24a9f8f0',
    companyId: '1c7e54de-213e-4aad-b4ab-e2a2308cc589',
    modules: [
      { code: 'platform.foundation', name: 'Plataforma Base', version: 1, status: 'ENTITLED', required: true },
      { code: 'digital_sales.ecommerce', name: 'E-commerce', version: 1, status: 'CONTRACTED', required: false },
      { code: 'erp.catalog', name: 'Catálogo', version: 1, status: 'CONTRACTED', required: false },
      { code: 'erp.inventory', name: 'Inventario', version: 1, status: 'CONTRACTED', required: false },
      { code: 'erp.orders', name: 'Pedidos', version: 1, status: 'CONTRACTED', required: false },
    ],
    installations: [{
      id: '9dd0e31d-1dd2-4a69-b383-7fe0c76ad113', reference: 'portugal-standard-pilot',
      environment: 'DEV', region: 'eu-west-1', status: 'AWAITING_APPROVAL', version: 3,
      profile: 'STANDARD_SERVERLESS',
      assessment: {
        id: '0f0c5638-529b-4dd3-a90c-087f525084c0', companyId: '1c7e54de-213e-4aad-b4ab-e2a2308cc589',
        recommendedProfile: 'STANDARD_SERVERLESS', status: 'APPROVED', version: 2,
        answers: { monthlyOrders: 1000, catalogSkus: 5000, stores: 1, nodes: 1, requiresFinance: false, relationalReporting: false },
      },
      connection: { reference: 'nexus://aws/portugal-pilot', accountLabel: 'Cuenta AWS Portugal · terminación 9012', region: 'eu-west-1', status: 'CONNECTED', checkedAt: '2026-11-26T09:00:00Z' },
      plans: [{ id: 'ba5b071f-4dad-433e-9830-c3cb4e04e47b', version: 1, profile: 'STANDARD_SERVERLESS', manifestSha256: MANIFEST_REF, status: 'AWAITING_APPROVAL', optimisticVersion: 1, createdAt: '2026-11-26T09:15:00Z' }],
      runs: [],
    }],
  };
}

export const controlPlaneHandlers = [
  http.get(mock('/admin/customers/:id/control-plane'), async ({ params }) => {
    await latency(150);
    if (!currentMember()) return unauthenticated();
    const id = String(params.id);
    if (!db.customers.get(id)) return fail(404, 'No existe esa cuenta.', 'customer_not_found');
    return HttpResponse.json(controlPlane(id));
  }),
  http.post(mock('/admin/customers/:id/control-plane/plans/:planId/decision'), async () => {
    await latency(200);
    const member = currentMember();
    if (!member) return unauthenticated();
    if (!can(member.role, 'customers.provisioningApprove')) return forbidden();
    return HttpResponse.json({ ok: true });
  }),
];
