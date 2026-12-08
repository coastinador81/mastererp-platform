import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { api, ApiError } from '@/shared/api/client';
import { ProjectPreparation } from '../components/ProjectPreparation';
import { MODEL_CONSENT, type Candidate, type PreparationOperation } from '../model/preparation';

vi.mock('@/modules/auth', () => ({ currentAccountEmail: () => 'owner@example.test' }));

const SETUP = '/connections/google-cloud/setup';
// Las palabras son del dueño (decisión del 08-12-2026) y las dice igual el servidor.
const NEWER = 'Empezaste otra preparación después de esta. Continúa con la más reciente.';
const PROJECT: Candidate = { projectId: 'nuevo', projectName: 'Tienda nueva', prepared: false,
  checks: { billing: 'enabled', vertex: 'enabled', permissions: 'enabled', credits: 'unverified', ready: true } };
/** Preparación en marcha: Google está dando acceso a la IA y ya toca volver a mirarlo. */
const underway = (id: string, projectId = 'nuevo'): PreparationOperation => ({ id, status: 'preparing', step: 'model', projectId, projectName: 'Tienda nueva', message: '',
  canResume: false, canDiagnose: true, modelTest: 'not_started', modelTestConsent: true, billingAccountName: null,
  accessCheck: { status: 'waiting', nextCheckAt: new Date(Date.now() - 1000).toISOString(), message: 'Google está preparando el acceso.' } });
/** Lo que guarda el servidor: la última preparación del cliente y lo que responde al revisarla. */
let server: { latest: PreparationOperation | null; review: ApiError | null };

beforeEach(() => {
  server = { latest: underway('la-de-esta-tarjeta'), review: null };
  vi.spyOn(api, 'get').mockImplementation(async path => {
    if (path === SETUP) return { operation: server.latest, connection: { status: 'connected' } } as never;
    throw new Error(`Consulta inesperada: ${path}`);
  });
  vi.spyOn(api, 'post').mockImplementation(async path => {
    if (path === `${SETUP}/la-de-esta-tarjeta/diagnostics` && server.review) throw server.review;
    throw new Error(`Envío inesperado: ${path}`);
  });
});
afterEach(() => vi.restoreAllMocks());

/** La tarjeta sigue una preparación que el cliente dejó en marcha con la prueba de IA ya autorizada. */
function mount() {
  const onResult = vi.fn(), onChange = vi.fn();
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <ProjectPreparation account="owner@example.test" project={PROJECT} current="Tienda actual" initial={underway('la-de-esta-tarjeta')} disabled={false}
      onResult={onResult} onChange={onChange} onAuthorize={vi.fn()} onRefused={vi.fn()} />
  </QueryClientProvider>);
  return { onResult, onChange };
}
/** Lo dice arriba y no ofrece nada que pueda costar: ni la casilla, ni preparar, ni reintentar. */
async function saysAndOffersNothingPaid(text: string) {
  expect(await screen.findByText(text)).toBeVisible();
  expect(screen.getByRole('heading', { name: 'No he podido terminar de preparar tu proyecto' })).toBeVisible();
  expect(screen.queryByRole('heading', { name: 'Este proyecto aún no está listo para Uony' })).not.toBeInTheDocument();
  expect(screen.queryByRole('checkbox')).not.toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Preparar este proyecto' })).not.toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Volver a intentar' })).not.toBeInTheDocument();
  expect(screen.getByRole('region', { name: 'Preparar este proyecto' })).toHaveAttribute('aria-busy', 'false');
}

it('si al consultar hay otra preparación más reciente, lo dice y no ofrece empezar otra con coste', async () => {
  // Desde otra pestaña el cliente ha empezado después la de otro proyecto.
  server.latest = underway('la-mas-reciente', 'otro');
  const { onResult, onChange } = mount();
  await saysAndOffersNothingPaid(NEWER);
  // La anterior ni se revisa ni se toca, y nada se da por terminado.
  expect(api.post).not.toHaveBeenCalled();
  expect(onResult).not.toHaveBeenCalled();
  // Para seguir con la más reciente elige su proyecto: es lo único que se le ofrece.
  await userEvent.click(screen.getByRole('button', { name: 'Cambiar de proyecto' }));
  expect(onChange).toHaveBeenCalledTimes(1);
});

it.each([NEWER, 'El proyecto conectado ha cambiado. Conservamos la preparación anterior.'])(
  'si el servidor rechaza la revisión porque la selección ha cambiado, enseña sus palabras tal cual: «%s»', async message => {
    server.review = new ApiError(409, { error: 'setup_project_changed', message });
    const { onResult } = mount();
    await saysAndOffersNothingPaid(message);
    expect(api.post).toHaveBeenCalledTimes(1);
    expect(onResult).not.toHaveBeenCalled();
    expect(screen.getByRole('button', { name: 'Cambiar de proyecto' })).toBeEnabled();
  });

it('sin ninguna preparación guardada no hay otra con la que seguir: vuelve a ofrecer prepararlo, con su autorización', async () => {
  server.latest = null;
  mount();
  expect(await screen.findByRole('heading', { name: 'Este proyecto aún no está listo para Uony' })).toBeVisible();
  expect(screen.getByRole('checkbox', { name: MODEL_CONSENT })).not.toBeChecked();
  expect(screen.queryByText(NEWER)).not.toBeInTheDocument();
});
