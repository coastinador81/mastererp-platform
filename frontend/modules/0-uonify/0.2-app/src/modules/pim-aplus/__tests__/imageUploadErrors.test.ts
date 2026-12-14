import { ApiError } from '@/shared/api/client';
import { toast } from '@/shared/ui';
import { aplusApi } from '../api/aplusApi';
import { handleImageUploadWithToast } from '../api/imageUpload';

/**
 * Subir una imagen al A+: el aviso de error va siempre en español. Lo que no redacta el servidor lo redacta
 * la web; nunca sale el texto del navegador («signal timed out», «Failed to fetch»).
 */
const ENGLISH = /timed out|Failed to fetch|aborted|Error reading file/i;
const TOAST_ID = 'aviso-de-la-subida';
const file = new File([new Uint8Array(64)], 'foto.jpg', { type: 'image/jpeg' });
const error = () => vi.mocked(toast.error);

beforeEach(() => {
  // jsdom no decodifica imágenes: la foto «carga» con medidas válidas.
  vi.stubGlobal('Image', class {
    onload: (() => void) | null = null;
    onerror: (() => void) | null = null;
    width = 1500;
    height = 1500;
    set src(_value: string) { queueMicrotask(() => this.onload?.()); }
  });
  URL.createObjectURL = vi.fn(() => 'blob:foto');
  URL.revokeObjectURL = vi.fn();
  vi.spyOn(console, 'warn').mockImplementation(() => undefined);
  vi.spyOn(toast, 'loading').mockReturnValue(TOAST_ID);
  vi.spyOn(toast, 'error').mockImplementation(() => TOAST_ID);
});
afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); });

const shown = async (failure: unknown) => {
  vi.spyOn(aplusApi, 'getAplusUploadDestination').mockRejectedValue(failure);
  await expect(handleImageUploadWithToast(file, 970, 300)).rejects.toBe(failure);
  expect(error()).toHaveBeenCalledTimes(1);
  const [text, options] = error().mock.calls[0];
  expect(options).toEqual({ id: TOAST_ID });
  expect(String(text)).not.toMatch(ENGLISH);
  return text;
};

it.each([
  ['Amazon no contesta a tiempo (Chrome)', Object.assign(new Error('signal timed out'), { name: 'TimeoutError' }), 'La operación ha superado el tiempo máximo de espera (300 s).'],
  ['Amazon no contesta a tiempo (Firefox)', Object.assign(new Error('The operation timed out.'), { name: 'TimeoutError' }), 'La operación ha superado el tiempo máximo de espera (300 s).'],
  ['sin conexión', new TypeError('Failed to fetch'), 'Sin conexión. Revisa tu red e inténtalo de nuevo.'],
  ['fallo sin texto del servidor', new ApiError(500, {}), 'La petición ha fallado (500).'],
  ['algo que no es un error', 'boom', 'Error al preparar imagen'],
])('%s: el aviso va en español', async (_name, failure, text) => {
  expect(await shown(failure)).toBe(text);
});

it.each([
  ['error del cuerpo', new ApiError(400, { body: { error: 'La imagen no cumple las normas de Amazon' } }), 'La imagen no cumple las normas de Amazon'],
  ['error', new ApiError(400, { error: 'Imagen rechazada' }), 'Imagen rechazada'],
  ['mensaje', new ApiError(400, { message: 'Vuelve a subirla' }), 'Vuelve a subirla'],
])('si el servidor da su texto (%s), manda ese', async (_name, failure, text) => {
  expect(await shown(failure)).toBe(text);
});

it('los avisos propios de la subida se enseñan tal cual', async () => {
  vi.spyOn(aplusApi, 'getAplusUploadDestination').mockResolvedValue({});
  await expect(handleImageUploadWithToast(file, 970, 300)).rejects.toThrow('No se recibió upload destination de Amazon');
  expect(error()).toHaveBeenCalledWith('No se recibió upload destination de Amazon', { id: TOAST_ID });
});

it('una imagen que no cumple las medidas lo dice con las normas, sin llamar a Amazon', async () => {
  const destination = vi.spyOn(aplusApi, 'getAplusUploadDestination');
  await expect(handleImageUploadWithToast(file, 2000, 2000)).rejects.toThrow(/Imagen muy pequeña/);
  expect(error()).toHaveBeenCalledWith('Imagen muy pequeña. Mínimo: 2000x2000px (actual: 1500x1500px)', { id: TOAST_ID });
  expect(destination).not.toHaveBeenCalled();
});
