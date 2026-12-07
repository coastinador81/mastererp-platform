import { ApiError } from '@/shared/api/client';
import {
  createEstudioElement, estudioElementOf, estudioElementServerError, estudioPhotoProblem, listEstudioElements,
  validateEstudioElementDraft,
} from '../api/estudioElements';

// Cliente de Elementos del Estudio (paso 4.1): contrato GET/POST /api/uony/estudio/elements, card-safe y fail-closed.
vi.mock('@/shared/api/config', () => ({ USE_MOCKS: false, API_BASE: '/api', apiUrl: (path: string) => `/api${path}` }));

const ID1 = '3f1d2c4b-5a6e-4f70-8a9b-0c1d2e3f4a5b';
const ID2 = '7c6b5a49-3827-4165-8a43-2b1c0d9e8f7a';
const photo = (name = 'salon.jpg', type = 'image/jpeg', size = 2048) => new File([new Uint8Array(size)], name, { type });

function respond(status: number, body: unknown) {
  const fetchMock = vi.fn(async () => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } }));
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

afterEach(() => vi.unstubAllGlobals());

it('lista solo los campos card-safe, ordenada por nombre', async () => {
  const fetchMock = respond(200, { elements: [
    { id: ID1, type: 'place', name: 'Salón', photoCount: 3, gcsUri: 'gs://bucket/objeto', sha256: 'abc' },
    { id: ID2, type: 'character', name: 'Ana', photoCount: 1 },
  ] });
  const elements = await listEstudioElements();
  expect(elements).toEqual([
    { id: ID2, type: 'character', name: 'Ana', photoCount: 1 },
    { id: ID1, type: 'place', name: 'Salón', photoCount: 3 },
  ]);
  expect(JSON.stringify(elements)).not.toContain('gs://');
  const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
  expect(url).toBe('/api/uony/estudio/elements');
  expect(init.method).toBe('GET');
  expect(init.credentials).toBe('include');
});

it('falla cerrado si la lista no tiene la forma del contrato', async () => {
  respond(200, { elements: [{ id: ID1, type: 'persona', name: 'Ana', photoCount: 1 }] });
  await expect(listEstudioElements()).rejects.toMatchObject({ status: 502 });
  respond(200, { items: [] });
  await expect(listEstudioElements()).rejects.toMatchObject({ status: 502 });
  expect(estudioElementOf({ id: 'no-uuid', type: 'style', name: 'Luz', photoCount: 1 })).toBeNull();
  expect(estudioElementOf({ id: ID1, type: 'style', name: '   ', photoCount: 1 })).toBeNull();
  expect(estudioElementOf({ id: ID1, type: 'style', name: 'Luz', photoCount: 1.5 })).toBeNull();
});

it('crea con multipart: type, name recortado y files repetido; devuelve el elemento validado', async () => {
  const fetchMock = respond(201, { element: { id: ID1, type: 'place', name: 'Salón', photoCount: 2 } });
  const files = [photo('a.jpg'), photo('b.png', 'image/png')];
  const element = await createEstudioElement({ type: 'place', name: '  Salón ', files });
  expect(element).toEqual({ id: ID1, type: 'place', name: 'Salón', photoCount: 2 });
  const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
  expect(url).toBe('/api/uony/estudio/elements');
  expect(init.method).toBe('POST');
  const body = init.body as FormData;
  expect(body).toBeInstanceOf(FormData);
  expect(body.get('type')).toBe('place');
  expect(body.get('name')).toBe('Salón');
  expect(body.getAll('files').map(file => (file as File).name)).toEqual(['a.jpg', 'b.png']);
  // El navegador pone el boundary del multipart: no se fuerza JSON.
  expect((init.headers as Record<string, string>)['Content-Type']).toBeUndefined();
});

it('al crear, una respuesta sin elemento válido es un error', async () => {
  respond(201, { element: { id: ID1, type: 'place', name: 'Salón' } });
  await expect(createEstudioElement({ type: 'place', name: 'Salón', files: [photo()] })).rejects.toMatchObject({ status: 502 });
});

it('valida tipo, nombre y de 1 a 3 fotos JPG o PNG de hasta 10 MB', () => {
  expect(validateEstudioElementDraft({ type: null, name: ' ', files: [] })).toEqual({
    type: 'Elige qué tipo de elemento es.', name: 'Ponle un nombre: así lo reconocerá Uony.', files: 'Sube al menos una foto.' });
  expect(validateEstudioElementDraft({ type: 'style', name: 'x'.repeat(121), files: [photo()] }).name).toMatch(/120/);
  expect(validateEstudioElementDraft({ type: 'style', name: 'Luz', files: [photo(), photo(), photo(), photo()] }).files)
    .toBe('Como máximo 3 fotos.');
  expect(validateEstudioElementDraft({ type: 'style', name: 'Luz', files: [photo()] })).toEqual({});
  expect(estudioPhotoProblem(photo('luz.webp', 'image/webp'))).toBe('«luz.webp» no es una foto JPG o PNG.');
  expect(estudioPhotoProblem(photo('grande.jpg', 'image/jpeg', 10 * 1024 * 1024 + 1))).toMatch(/10 MB/);
  expect(estudioPhotoProblem(photo('justa.jpg', 'image/jpeg', 10 * 1024 * 1024))).toBeNull();
});

it('traduce cada código del servidor a un mensaje en llano y sin datos internos', () => {
  const failure = (status: number, error: string) => new ApiError(status, { error, message: 'gs://bucket interno' });
  expect(estudioElementServerError(failure(409, 'element_name_taken'))).toEqual({ field: 'name', message: 'Ya tienes un elemento con ese nombre. Elige otro.' });
  expect(estudioElementServerError(failure(409, 'element_duplicate_photos')).field).toBe('files');
  expect(estudioElementServerError(failure(413, 'upload_too_large')).field).toBe('files');
  // El 413 del tope de cuerpo del servidor (antes de llegar a la ruta) también se enseña junto a las fotos.
  expect(estudioElementServerError(failure(413, 'body_too_large')).field).toBe('files');
  expect(estudioElementServerError(failure(409, 'cloud_not_ready')).message).toMatch(/conecta antes tu Google Cloud/);
  expect(estudioElementServerError(failure(403, 'pilot_only')).message).toBe('Los elementos aún no están disponibles para tu cuenta.');
  expect(estudioElementServerError(failure(503, 'upload_unavailable')).field).toBe('general');
  expect(estudioElementServerError(failure(422, 'element_invalid')).field).toBe('general');
  expect(estudioElementServerError(new TypeError('Failed to fetch')).message).toMatch(/Sin conexión/);
  for (const code of ['element_name_taken', 'pilot_only', 'otro_codigo']) {
    expect(estudioElementServerError(failure(500, code)).message).not.toContain('gs://');
  }
});
