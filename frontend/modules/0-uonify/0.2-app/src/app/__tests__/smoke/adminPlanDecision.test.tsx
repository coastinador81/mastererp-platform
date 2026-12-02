import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { api } from '@/shared/api/client';
import { mock } from '@/shared/mocks/utils';
import { queryClient } from '@/shared/api/queryClient';
import { collectConsoleErrors, renderApp, server, setupSmokeServer, settle } from './harness';

/** Forma mínima del plano de control que necesitan estas pruebas (no se importa el módulo admin). */
interface ControlPlanePayload {
  installations: { plans: { version: number; optimisticVersion: number }[] }[];
}

/**
 * Contrato de la decisión del plan de instalación (control de instalaciones de Andrea).
 * El frontend envía únicamente { decision, reason, version }; nunca planSha256, y la
 * versión que viaja es la optimista del plan pendiente. Un 409 recarga el plano de
 * control; un 403 o un 500 no. Ninguna huella del manifiesto llega al navegador.
 */

setupSmokeServer();
const errors = collectConsoleErrors();

beforeAll(async () => {
  // Acceso simulado completo del panel (superadmin con permiso de aprovisionamiento).
  const email = await api.post<{ challengeId: string; preview: { message: string } }>('/admin/auth/email/start', { email: 'laura@uonify.com' });
  const mfa = await api.post<{ mfaChallengeId: string; preview: { message: string } }>('/admin/auth/email/verify', { challengeId: email.challengeId, code: email.preview.message.match(/\b\d{6}\b/)![0] });
  const session = await api.post<{ authenticated: boolean }>('/admin/auth/mfa/verify', { mfaChallengeId: mfa.mfaChallengeId, method: 'totp', code: mfa.preview.message.match(/\b\d{6}\b/)![0] });
  expect(session.authenticated).toBe(true);
});

async function firstCustomerId(): Promise<string> {
  const { customers } = await api.get<{ customers: { id: string }[] }>('/admin/customers');
  return customers[0].id;
}

test.each([
  ['Aprobar plan', 'APPROVED'],
  ['Rechazar', 'REJECTED'],
] as const)('«%s» envía solo { decision, reason, version } con la versión optimista', async (buttonName, decision) => {
  const customerId = await firstCustomerId();
  const base = await api.get<ControlPlanePayload>(`/admin/customers/${customerId}/control-plane`);
  // version (lo que se muestra) distinto de optimisticVersion (lo que viaja): así la
  // prueba distingue que se envía optimisticVersion y no version.
  const plane: ControlPlanePayload = {
    ...base,
    installations: base.installations.map((inst, index) =>
      index === 0 ? { ...inst, plans: inst.plans.map((plan, j) => (j === 0 ? { ...plan, version: 3, optimisticVersion: 7 } : plan)) } : inst),
  };

  let captured: unknown;
  server.use(
    http.get(mock('/admin/customers/:id/control-plane'), () => HttpResponse.json(plane)),
    http.post(mock('/admin/customers/:id/control-plane/plans/:planId/decision'), async ({ request }) => {
      captured = await request.json();
      return HttpResponse.json({ ok: true });
    }),
  );

  const user = userEvent.setup();
  renderApp(`/admin/clientes/${customerId}/instalaciones`);
  await user.click(await screen.findByRole('button', { name: buttonName }));

  await waitFor(() => expect(captured).toBeDefined());
  expect(captured).toEqual({ decision, reason: expect.any(String), version: 7 });
  expect(captured).not.toHaveProperty('planSha256');
  expect(errors).toEqual([]);
});

test.each([
  [409, 'recarga', 1],
  [403, 'no recarga', 0],
  [500, 'no recarga', 0],
] as const)('un %i %s el plano de control tras la decisión', async (status, _label, delta) => {
  const customerId = await firstCustomerId();
  const base = await api.get<ControlPlanePayload>(`/admin/customers/${customerId}/control-plane`);

  let gets = 0;
  server.use(
    http.get(mock('/admin/customers/:id/control-plane'), () => { gets += 1; return HttpResponse.json(base); }),
    http.post(mock('/admin/customers/:id/control-plane/plans/:planId/decision'), () =>
      HttpResponse.json({ error: 'conflicto', message: 'El plan ha cambiado.' }, { status })),
  );

  const user = userEvent.setup();
  renderApp(`/admin/clientes/${customerId}/instalaciones`);
  const button = await screen.findByRole('button', { name: 'Aprobar plan' });
  await settle(); // primera carga del plano de control
  const before = gets;

  await user.click(button);
  await waitFor(() => expect(queryClient.isMutating()).toBe(0));
  await settle(); // si hubiera recarga, ya habría terminado

  expect(gets).toBe(before + delta);
});

test('la vista del plan no muestra ninguna huella técnica del manifiesto', async () => {
  const customerId = await firstCustomerId();
  renderApp(`/admin/clientes/${customerId}/instalaciones`);
  await screen.findByRole('button', { name: 'Aprobar plan' });
  await settle();

  expect(screen.queryByText(/Ver huella técnica del plan/i)).toBeNull();
  expect(screen.queryByText(/huella técnica/i)).toBeNull();
  // Ninguna tira de 64 (o más) hex en el texto renderizado. Sin lookarounds: textContent
  // junta los textos sin espacios, así que una huella pegada a una palabra acabada en hex
  // formaría una tira más larga que un patrón acotado no vería.
  expect(document.body.textContent ?? '').not.toMatch(/[0-9a-fA-F]{64}/);
  expect(errors).toEqual([]);
});
