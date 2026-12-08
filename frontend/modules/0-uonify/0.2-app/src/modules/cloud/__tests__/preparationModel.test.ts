import { ApiError } from '@/shared/api/client';
import type { ProjectChecks } from '../model/projectChecks';
import {
  NEWER_PREPARATION, deadEnd, officialGooglePage, preparationCopy, preparationKind, preparationLimit, preparationSteps, prepared, termsPending, underway, type PreparationOperation,
} from '../model/preparation';

const checks = (values: Partial<ProjectChecks>): ProjectChecks => ({ billing: 'enabled', vertex: 'enabled', permissions: 'enabled', credits: 'unverified', ready: false, ...values });
const operation = (values: Partial<PreparationOperation>): PreparationOperation => ({ id: 'a', status: 'action_required', step: 'model', projectId: 'p', projectName: 'Tienda',
  message: '', canResume: true, modelTest: 'not_started', modelTestConsent: true, billingAccountName: null, ...values });
const states = (...args: Parameters<typeof preparationSteps>) => preparationSteps(...args).map(step => [step.state, step.tone]);

describe('los cuatro pasos de la tarjeta', () => {
  it('sin preparación salen de lo que Google ha dicho del proyecto: lo que falta se señala y lo demás espera', () => {
    expect(states(checks({ vertex: 'missing', permissions: 'unknown' }), null, false)).toEqual([
      ['Comprobado', 'done'], ['Por activar', 'attention'], ['Pendiente', 'pending'], ['Pendiente', 'pending']]);
    // Lo que Google no ha podido comprobar no se da por hecho ni por fallado.
    expect(states(checks({ billing: 'unknown' }), null, false)[0]).toEqual(['Pendiente', 'pending']);
    expect(states(null, null, false).map(([state]) => state)).toEqual(['Pendiente', 'Pendiente', 'Pendiente', 'Pendiente']);
    // La prueba de IA nunca se da por hecha por las comprobaciones del proyecto.
    expect(states(checks({ ready: true }), null, false)[3]).toEqual(['Pendiente', 'pending']);
  });

  it('preparando, el paso en curso lo dice y los siguientes siguen pendientes', () => {
    expect(states(checks({ vertex: 'missing' }), null, true).map(([state]) => state)).toEqual(['Comprobado', 'Activando…', 'Comprobado', 'Pendiente']);
    expect(states(null, operation({ status: 'preparing', step: 'billing' }), true)).toEqual([
      ['Comprobando…', 'active'], ['Pendiente', 'pending'], ['Pendiente', 'pending'], ['Pendiente', 'pending']]);
    expect(states(null, operation({ status: 'preparing', accessCheck: { status: 'waiting', nextCheckAt: null, message: '' } }), true)[3]).toEqual(['Esperando a Google', 'active']);
  });

  it('parada, señala el paso en que se quedó; un paso anterior a los cuatro no señala ninguno', () => {
    expect(states(null, operation({ step: 'permissions' }), false).map(([state]) => state)).toEqual(['Comprobado', 'Comprobado', 'Por revisar', 'Pendiente']);
    expect(states(null, operation({ step: 'services' }), false)[1]).toEqual(['Por activar', 'attention']);
    expect(states(null, operation({ step: 'project' }), false).map(([state]) => state)).toEqual(['Pendiente', 'Pendiente', 'Pendiente', 'Pendiente']);
    expect(states(null, operation({ status: 'unknown', modelTest: 'unknown' }), false)[3]).toEqual(['Sin confirmar', 'attention']);
    expect(states(null, operation({ status: 'ready', step: 'complete', modelTest: 'passed' }), false).map(([state]) => state)).toEqual(['Comprobado', 'Comprobado', 'Comprobado', 'Comprobado']);
  });
});

describe('en qué punto está la tarjeta', () => {
  it('solo «Listo» con las comprobaciones hechas y la prueba de IA pasada', () => {
    expect(prepared(operation({ status: 'ready', modelTest: 'passed' }))).toBe(true);
    expect(prepared(operation({ status: 'ready', modelTest: 'not_started' }))).toBe(false);
    expect(prepared(null)).toBe(false);
  });

  it('distingue por preparar, preparando, prueba sin confirmar y parada', () => {
    expect(preparationKind(null, false)).toBe('idle');
    expect(preparationKind(null, true)).toBe('running');
    // Solo falta la autorización de la prueba: se pide igual que al empezar.
    expect(preparationKind(operation({ modelTestConsent: false }), false)).toBe('idle');
    expect(preparationKind(operation({ status: 'preparing' }), false)).toBe('running');
    expect(preparationKind(operation({ status: 'unknown', modelTest: 'unknown', canRetryModel: true }), false)).toBe('retry');
    // Una prueba rechazada que aún no admite otra no ofrece autorizarla.
    expect(preparationKind(operation({ modelTest: 'failed', canRetryModel: false }), false)).toBe('stopped');
    expect(preparationKind(operation({ step: 'billing' }), false)).toBe('stopped');
  });

  it('con otra preparación más reciente no vuelve a «por preparar»: lo dice arriba con las palabras del aviso', () => {
    expect(preparationKind(null, false, true)).toBe('replaced');
    // Mientras el cliente hace otra cosa en la tarjeta, manda eso.
    expect(preparationKind(null, true, true)).toBe('running');
    expect(preparationCopy('replaced', null, '', NEWER_PREPARATION)).toEqual({ title: 'No he podido terminar de preparar tu proyecto',
      text: 'Empezaste otra preparación después de esta. Continúa con la más reciente.' });
  });

  it('explica cada parada en llano: la facturación con su frase y lo demás con lo que dice el servidor', () => {
    const billing = { kind: 'billing' as const, label: 'Revisar facturación en Google', message: 'Comprueba que tu facturación está activa.', url: null };
    expect(preparationCopy('stopped', operation({ recovery: billing })).text).toBe('A este proyecto le falta una cuenta de facturación activa en Google. Lo demás se conserva.');
    const policy = { kind: 'permissions' as const, label: 'Revisar políticas en Google', message: 'Una política de la organización de Google impide esta operación.', url: null };
    expect(preparationCopy('stopped', operation({ recovery: policy }))).toEqual({ title: 'No he podido terminar de preparar tu proyecto', text: policy.message });
    const quota = { kind: 'model' as const, label: 'Revisar límites de IA en Google', message: 'Google ha alcanzado un límite de uso de este proyecto.', url: null };
    expect(preparationCopy('retry', operation({ modelTest: 'failed', recovery: quota })).text).toBe(quota.message);
    expect(preparationCopy('retry', operation({ modelTest: 'unknown', recovery: quota })).text).toBe('Google no ha confirmado el resultado. No la repito por mi cuenta, porque puede tener coste.');
    // Con el tope alcanzado, el título lo dice y la explicación es la del servidor, se estuviera donde se estuviera.
    for (const kind of ['idle', 'retry'] as const) expect(preparationCopy(kind, kind === 'idle' ? null : operation({ modelTest: 'unknown' }), 'Has alcanzado el límite.')).toEqual({ title: 'Límite alcanzado', text: 'Has alcanzado el límite.' });
  });
});

it('solo enlaza la consola oficial de Google', () => {
  expect(officialGooglePage('https://console.cloud.google.com/billing?project=tienda')).toBe('https://console.cloud.google.com/billing?project=tienda');
  for (const url of ['https://console.cloud.google.com.example.test/billing', 'http://console.cloud.google.com/billing', 'https://usuario@console.cloud.google.com/billing', 'javascript:alert(1)', 'no es una dirección', '', null, undefined]) {
    expect(officialGooglePage(url)).toBeNull();
  }
});

it('reconoce el tope de preparaciones y las condiciones pendientes por el código del servidor', () => {
  expect(preparationLimit(new ApiError(429, { error: 'setup_limit', message: 'x' }))).toBe(true);
  expect(termsPending(new ApiError(403, { error: 'profile_required', message: 'x' }))).toBe(true);
  expect(preparationLimit(new ApiError(409, { error: 'setup_busy' }))).toBe(false);
  expect(termsPending(new TypeError('Failed to fetch'))).toBe(false);
});

describe('preparación en marcha y preparación sin salida', () => {
  it('está en marcha mientras el servidor prepara o Google da acceso', () => {
    expect(underway(operation({ status: 'preparing' }))).toBe(true);
    expect(underway(operation({ accessCheck: { status: 'waiting', nextCheckAt: null, message: '' } }))).toBe(true);
    expect(underway(operation({}))).toBe(false);
    expect(underway(null)).toBe(false);
  });

  it('no tiene salida si se detuvo antes de la prueba de IA y el servidor no deja retomarla, revisarla ni repetirla', () => {
    const stuck = operation({ step: 'project', canResume: false, canDiagnose: false, canRetryModel: false,
      recovery: { kind: 'diagnostics', label: 'Revisar conexión con Uony', message: '', url: null } });
    expect(deadEnd(stuck)).toBe(true);
    // Con cualquier salida, la preparación se conserva.
    expect(deadEnd({ ...stuck, canResume: true })).toBe(false);
    expect(deadEnd({ ...stuck, canDiagnose: true })).toBe(false);
    expect(deadEnd({ ...stuck, recovery: { kind: 'authorization', label: 'Volver a conectar Google', message: '', url: null } })).toBe(false);
    expect(deadEnd({ ...stuck, status: 'preparing' })).toBe(false);
    // Con una prueba de IA ya hecha no se ofrece otra por este camino: puede costar y el servidor decide cuándo se repite.
    expect(deadEnd({ ...stuck, status: 'unknown', modelTest: 'unknown' })).toBe(false);
    expect(deadEnd({ ...stuck, modelTest: 'failed' })).toBe(false);
    expect(deadEnd(null)).toBe(false);
  });
});
