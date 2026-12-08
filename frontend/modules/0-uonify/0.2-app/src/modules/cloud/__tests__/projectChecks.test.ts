import { CONNECTION_READY, authorizationExpired, projectOutcome } from '../model/projectChecks';

it('solo da por listo un proyecto con todo confirmado por Google', () => {
  expect(projectOutcome({ billing: 'enabled', vertex: 'enabled', permissions: 'enabled', credits: 'unverified', ready: true }))
    .toEqual({ ready: true, message: CONNECTION_READY });
  // Un «listo» que contradice sus propias comprobaciones no se anuncia como listo.
  expect(projectOutcome({ billing: 'enabled', vertex: 'unknown', permissions: 'enabled', ready: true }).ready).toBe(false);
});

it('dice en llano qué falta y qué no se ha podido comprobar', () => {
  expect(projectOutcome({ billing: 'missing', vertex: 'missing', permissions: 'unknown', ready: false }).message)
    .toBe('Google está conectado, pero tu proyecto aún no está listo. Falta configurar la facturación de Google y Vertex AI. No he podido comprobar los permisos de uso. Complétalo en Google y vuelve a comprobar.');
  expect(projectOutcome({ billing: 'enabled', vertex: 'unknown', permissions: 'unknown', ready: false }).message)
    .toBe('Google está conectado, pero tu proyecto aún no está listo. No he podido comprobar Vertex AI y los permisos de uso. Vuelve a comprobar en un momento.');
  expect(projectOutcome(null)).toEqual({ ready: false, message: 'Google está conectado, pero no he podido comprobar tu proyecto. Vuelve a comprobarlo en un momento.' });
});

it('distingue un permiso caducado de cualquier otro fallo', () => {
  expect(authorizationExpired({ data: { error: 'reauthorize' } })).toBe(true);
  expect(authorizationExpired({ data: { error: 'google_unavailable' } })).toBe(false);
  expect(authorizationExpired(new Error('reauthorize'))).toBe(false);
  expect(authorizationExpired(null)).toBe(false);
});
