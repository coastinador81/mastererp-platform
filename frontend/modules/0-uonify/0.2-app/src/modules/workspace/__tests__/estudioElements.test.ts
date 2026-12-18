import { ApiError } from '@/shared/api/client';
import { forgetSharedRead } from '../api/sharedRead';
import {
  createEstudioElement, estudioElementOf, estudioElementServerError, estudioElementThumbUrl, estudioPhotoProblem,
  estudioPhotoProblemOf, listEstudioElements, readEstudioElementPhoto, validateEstudioElementDraft,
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

afterEach(() => { vi.unstubAllGlobals(); forgetSharedRead(); });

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

it('solo un personaje trae voz, y solo una de las cuatro', () => {
  expect(estudioElementOf({ id: ID1, type: 'character', name: 'Ana', photoCount: 1, voice: 'Kore' })?.voice).toBe('Kore');
  expect(estudioElementOf({ id: ID1, type: 'character', name: 'Ana', photoCount: 1, voice: 'Otra' })?.voice).toBeUndefined();
  expect(estudioElementOf({ id: ID1, type: 'product', name: 'Reloj', photoCount: 1, voice: 'Kore' })?.voice).toBeUndefined();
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
  expect(validateEstudioElementDraft({ type: 'place', name: 'x'.repeat(121), files: [photo()] }).name).toMatch(/120/);
  expect(validateEstudioElementDraft({ type: 'place', name: 'Luz', files: [photo(), photo(), photo(), photo()] }).files)
    .toBe('Como máximo 3 fotos.');
  expect(validateEstudioElementDraft({ type: 'place', name: 'Luz', files: [photo()] })).toEqual({});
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

// Fotos de un elemento (solo lectura): GET …/elements/{id}/photos/{pos}[?variant=thumb].
it('la miniatura de una foto es una dirección opaca: solo el id del elemento y la posición', () => {
  expect(estudioElementThumbUrl(ID1, 0)).toBe(`/api/uony/estudio/elements/${ID1}/photos/0?variant=thumb`);
  expect(estudioElementThumbUrl(ID1, 2)).toBe(`/api/uony/estudio/elements/${ID1}/photos/2?variant=thumb`);
});

it('lee la foto completa con la sesión y solo acepta una imagen JPG o PNG con contenido', async () => {
  const image = (type: string, size = 64) => vi.fn(async () => new Response(new Uint8Array(size), { status: 200, headers: { 'Content-Type': type } }));
  const fetchMock = image('image/png');
  vi.stubGlobal('fetch', fetchMock);
  const read = await readEstudioElementPhoto(ID1, 1);
  expect(read.type).toBe('image/png');
  expect(read.size).toBe(64);
  expect(fetchMock).toHaveBeenCalledWith(`/api/uony/estudio/elements/${ID1}/photos/1`, expect.objectContaining({ method: 'GET', credentials: 'include' }));
  // Cualquier otra cosa falla cerrado: una página, un JSON con éxito, otro tipo de imagen o una imagen vacía.
  for (const [type, size] of [['text/html', 64], ['application/json', 64], ['image/svg+xml', 64], ['image/jpeg', 0]] as const) {
    vi.stubGlobal('fetch', image(type, size));
    await expect(readEstudioElementPhoto(ID1, 0)).rejects.toMatchObject({ status: 502 });
  }
});

it('si el servidor niega la foto, el motivo sale del código del contrato', async () => {
  const cases = [
    [404, 'element_not_found', 'missing'], [404, 'photo_not_found', 'missing'], [409, 'cloud_not_ready', 'cloud'],
    [403, 'pilot_only', 'pilot'], [503, 'photo_unavailable', 'unavailable'],
  ] as const;
  for (const [status, error, problem] of cases) {
    respond(status, { error, message: 'Motivo del servidor.' });
    const failure = await readEstudioElementPhoto(ID1, 0).catch((caught: unknown) => caught);
    expect(failure).toBeInstanceOf(ApiError);
    expect((failure as ApiError).status).toBe(status);
    expect((failure as ApiError).data).toEqual({ error, message: 'Motivo del servidor.' });
    expect(estudioPhotoProblemOf(failure)).toBe(problem);
  }
  // Sin código legible vale el estado; lo desconocido y un corte de red son un fallo pasajero, que se puede reintentar.
  expect(estudioPhotoProblemOf(new ApiError(404, null))).toBe('missing');
  expect(estudioPhotoProblemOf(new ApiError(409, null))).toBe('cloud');
  expect(estudioPhotoProblemOf(new ApiError(403, null))).toBe('pilot');
  expect(estudioPhotoProblemOf(new ApiError(500, null))).toBe('unavailable');
  expect(estudioPhotoProblemOf(new ApiError(403, { error: 'otra_cosa' }))).toBe('unavailable');
  expect(estudioPhotoProblemOf(new TypeError('Failed to fetch'))).toBe('unavailable');
});
