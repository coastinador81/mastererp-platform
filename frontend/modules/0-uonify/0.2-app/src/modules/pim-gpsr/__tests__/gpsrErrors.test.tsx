import { act, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { ApiError, api } from '@/shared/api/client';
import { pimStore, type PimProduct, type PimTabDefinition } from '@/shared/pim';
import { toast } from '@/shared/ui';
import { updateGPSR } from '../api/gpsrApi';
import { GpsrTab } from '../components/GpsrTab';
import { buildGpsrPayload, GPSR_DEFAULTS } from '../model/gpsr';
import { makeContext, renderTab } from './helpers';

/**
 * «Guardar GPSR en Amazon»: lo que no redacta el servidor va en español. Nunca los textos de axios del
 * original («timeout of 300000ms exceeded», «Request failed with status code 500», «Network Error»).
 */
const ENGLISH = /timeout of|exceeded|Request failed|status code|Network Error|Failed to fetch|aborted/i;
const OFFLINE = 'Sin conexión. Revisa tu red e inténtalo de nuevo.';
const payload = buildGpsrPayload({ sku: 'UON-1', productType: 'TOY' }, GPSR_DEFAULTS);
const hanging = (signal?: AbortSignal) => new Promise<never>((_, reject) => {
  signal?.addEventListener('abort', () => reject(new DOMException('signal is aborted without reason', 'AbortError')));
});

afterEach(() => { vi.useRealTimers(); vi.restoreAllMocks(); act(() => toast.dismiss()); pimStore.clear(); });

it.each([
  ['sin texto del servidor', new ApiError(500, {}), 'La petición ha fallado (500).'],
  ['con el detalle del servidor', new ApiError(400, { error: 'Falta el SKU del producto.' }), 'Falta el SKU del producto.'],
  ['sin conexión', new TypeError('Failed to fetch'), OFFLINE],
])('%s: el error se redacta en español', async (_name, failure, text) => {
  vi.spyOn(api, 'patch').mockRejectedValue(failure);
  const message = await updateGPSR(payload).catch((error: Error) => error.message);
  expect(message).toBe(text);
  expect(message).not.toMatch(ENGLISH);
});

it('si Amazon no contesta a tiempo, lo dice en español con sus segundos', async () => {
  vi.useFakeTimers();
  vi.spyOn(api, 'patch').mockImplementation((_path, _body, options) => hanging(options?.signal));
  const pending = updateGPSR(payload).catch((error: Error) => error.message);
  await vi.advanceTimersByTimeAsync(300_000);
  expect(await pending).toBe('La operación ha superado el tiempo máximo de espera (300 s).');
});

describe('aviso de la pestaña', () => {
  const tab: PimTabDefinition = { key: 'gpsr', label: 'GPSR', icon: 'shield', component: GpsrTab };
  const product = { sku: 'UON-1', name: 'Taza', productType: 'TOY' } as PimProduct;
  const save = async () => {
    renderTab(tab, makeContext(product));
    await userEvent.click(screen.getByRole('button', { name: 'Guardar GPSR en Amazon' }));
  };

  it.each([
    ['sin conexión', new TypeError('Failed to fetch'), `❌ Error actualizando GPSR: ${OFFLINE}`],
    ['fallo sin texto del servidor', new ApiError(503, {}), '❌ Error actualizando GPSR: La petición ha fallado (503).'],
    ['algo que no es un error', 'boom', '❌ Error actualizando GPSR: No se ha podido completar. Inténtalo de nuevo.'],
  ])('%s: el aviso va en español', async (_name, failure, shown) => {
    vi.spyOn(api, 'patch').mockRejectedValue(failure);
    await save();
    expect(await screen.findByText(shown)).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(ENGLISH);
  });
});
