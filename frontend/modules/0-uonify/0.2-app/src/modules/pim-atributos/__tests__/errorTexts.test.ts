import { ApiError, api } from '@/shared/api/client';
import { toast } from '@/shared/ui';
import { generateTitle, updateShopifyProductRequest } from '../api/atributosApi';
import { updateShopifyProduct } from '../api/channelSync';
import { apiErrorText, localErrorText, timed, timeoutText } from '../api/http';

/**
 * Avisos de Atributos que no redacta el servidor: siempre en español. Nunca el texto de axios del original
 * («timeout of 60000ms exceeded», «Request failed with status code 500») ni el del navegador («Failed to fetch»).
 */
vi.mock('../api/atributosApi', async original => ({ ...(await original<typeof import('../api/atributosApi')>()), updateShopifyProductRequest: vi.fn() }));

const ENGLISH = /timeout of|exceeded|Request failed|status code|Failed to fetch|timed out|aborted/i;
const OFFLINE = 'Sin conexión. Revisa tu red e inténtalo de nuevo.';
/** Una llamada que no contesta: solo termina cuando se corta, como hace el navegador. */
const hanging = (signal?: AbortSignal) => new Promise<never>((_, reject) => {
  signal?.addEventListener('abort', () => reject(new DOMException('signal is aborted without reason', 'AbortError')));
});

afterEach(() => { vi.useRealTimers(); vi.restoreAllMocks(); vi.mocked(updateShopifyProductRequest).mockReset(); });

it('el tiempo agotado se dice en español, con sus segundos', async () => {
  vi.useFakeTimers();
  const check = expect(timed(60_000, hanging)).rejects.toThrow('La operación ha superado el tiempo máximo de espera (60 s).');
  await vi.advanceTimersByTimeAsync(60_000);
  await check;
  expect(timeoutText(300_000)).toBe('La operación ha superado el tiempo máximo de espera (300 s).');
});

it('un fallo que no es de tiempo pasa tal cual, y una respuesta a tiempo también', async () => {
  const failure = new ApiError(500, {});
  await expect(timed(60_000, () => Promise.reject(failure))).rejects.toBe(failure);
  await expect(timed(60_000, async () => 'hecho')).resolves.toBe('hecho');
});

it('manda el texto del servidor; sin él, lo dice la web en español', () => {
  expect(apiErrorText(new ApiError(409, { error: 'Ese SKU ya existe en Shopify' }))).toBe('Ese SKU ya existe en Shopify');
  expect(apiErrorText(new ApiError(409, { message: 'Revisa el precio' }))).toBe('Revisa el precio');
  expect(apiErrorText(new ApiError(500, {}))).toBe('La petición ha fallado (500).');
  expect(apiErrorText(new ApiError(502, null))).toBe('La petición ha fallado (502).');
  expect(apiErrorText(new TypeError('Failed to fetch'))).toBe(OFFLINE);
  // Un corte por tiempo del navegador no tiene texto propio: decide quien llama.
  expect(apiErrorText(Object.assign(new Error('signal timed out'), { name: 'TimeoutError' }))).toBe('');
  expect(apiErrorText(new Error('El nombre y el SKU son obligatorios.'))).toBe('El nombre y el SKU son obligatorios.');
  expect(apiErrorText(undefined)).toBe('');
});

it('el texto de la web no arrastra el del navegador', () => {
  expect(localErrorText(new TypeError('Failed to fetch'))).toBe(OFFLINE);
  expect(localErrorText(new ApiError(503, { error: 'detalle interno' }))).toBe('La petición ha fallado (503).');
  expect(localErrorText('texto suelto')).toBe('');
});

it('generar el título: si Uony no contesta a tiempo, el aviso va en español', async () => {
  vi.useFakeTimers();
  vi.spyOn(api, 'post').mockImplementation((_path, _body, options) => hanging(options?.signal));
  const pending = generateTitle({ name: 'Taza' }).catch((error: Error) => error.message);
  await vi.advanceTimersByTimeAsync(60_000);
  const text = await pending;
  expect(text).toBe('La operación ha superado el tiempo máximo de espera (60 s).');
  expect(text).not.toMatch(ENGLISH);
});

it('generar el título: un fallo sin texto del servidor dice el estado en español', async () => {
  vi.spyOn(api, 'post').mockRejectedValue(new ApiError(500, {}));
  await expect(generateTitle({ name: 'Taza' })).rejects.toThrow('La petición ha fallado (500).');
});

it.each([
  ['sin texto del servidor', new ApiError(500, {}), '❌ Error: La petición ha fallado (500).'],
  ['sin conexión', new TypeError('Failed to fetch'), `❌ Error: ${OFFLINE}`],
  ['con texto del servidor', new ApiError(422, { error: 'Shopify no acepta ese precio' }), '❌ Error: Shopify no acepta ese precio'],
  ['corte por tiempo del navegador', Object.assign(new Error('signal timed out'), { name: 'TimeoutError' }), '❌ Error: Error desconocido'],
])('actualizar en Shopify, %s: el aviso va en español', async (_name, failure, shown) => {
  const error = vi.spyOn(toast, 'error').mockImplementation(() => 'aviso');
  vi.mocked(updateShopifyProductRequest).mockRejectedValue(failure);
  await expect(updateShopifyProduct('123', { name: 'Taza', sku: 'UON-1' })).resolves.toBe(false);
  expect(error).toHaveBeenCalledWith(shown);
  expect(String(error.mock.calls[0][0])).not.toMatch(ENGLISH);
});
