import { api, errorMessage, request } from './client';

afterEach(() => vi.unstubAllGlobals());

test.each([200, 404])('rechaza HTML con estado %s sin repetir el pago', async status => {
  const fetch = vi.fn(async () => new Response('<html>Uonify</html>', { status }));
  vi.stubGlobal('fetch', fetch);
  const error = await api.post('/billing/checkout', { planId: 'basic' }).catch(error => error);
  expect(error).toMatchObject({ name: 'ApiError', status });
  expect(errorMessage(error)).toContain('El servicio no ha respondido correctamente');
  expect(fetch).toHaveBeenCalledTimes(1);
});

test('conserva los errores JSON del servicio y permite texto explícito', async () => {
  vi.stubGlobal('fetch', vi.fn()
    .mockResolvedValueOnce(Response.json({ message: 'Elige otro plan.' }, { status: 409 }))
    .mockResolvedValueOnce(new Response('documento')));
  const error = await api.post('/billing/checkout', {}).catch(error => error);
  expect(errorMessage(error)).toBe('Elige otro plan.');
  await expect(api.get('/document', { responseType: 'text' })).resolves.toBe('documento');
});

test('un tiempo agotado nunca enseña el aviso en inglés del navegador: vale el texto de quien llama', () => {
  for (const text of ['signal timed out', 'The operation timed out.']) {
    // En el navegador ese aviso es un Error con nombre «TimeoutError» y el texto en inglés.
    const timeout = Object.assign(new Error(text), { name: 'TimeoutError' });
    expect(errorMessage(timeout)).toBe('No se ha podido completar. Inténtalo de nuevo.');
    expect(errorMessage(timeout, 'No podemos comprobar Amazon ahora.')).toBe('No podemos comprobar Amazon ahora.');
  }
  // Un aviso propio, escrito en español, se sigue enseñando.
  expect(errorMessage(new Error('La sesión ha cambiado.'))).toBe('La sesión ha cambiado.');
});

test.each(['POST', 'PUT', 'PATCH', 'DELETE'])('envía un único Content-Type JSON al escribir con %s', async method => {
  const fetch = vi.fn(async (_url: string, options?: RequestInit) => {
    expect(new Headers(options?.headers).get('content-type')).toBe('application/json');
    expect(options?.method).toBe(method);
    expect(options?.body).toBe(JSON.stringify({ version: 1 }));
    return Response.json({ ok: true });
  });
  vi.stubGlobal('fetch', fetch);
  await request(method, '/ecommerce/v1/companies/company/stores/store', {
    headers: { 'content-type': 'application/json' },
    body: { version: 1 },
  });
  expect(fetch).toHaveBeenCalledTimes(1);
});
