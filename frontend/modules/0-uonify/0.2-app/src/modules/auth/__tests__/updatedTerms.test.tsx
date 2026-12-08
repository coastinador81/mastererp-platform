import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClientProvider } from '@tanstack/react-query';
import { api, ApiError } from '@/shared/api/client';
import { queryClient } from '@/shared/api/queryClient';
import { UpdatedTerms } from '../components/UpdatedTerms';
import { AI_CLAUSE_TEXT, CONSENT_DOCUMENTS, TERMS_STEP_CONSENTS } from '../model/legal';
import { parseSession } from '../model/session';
import type { ConsentId, ConsentRecord } from '../model/types';
import { UPDATED_TERMS_RELOAD, termsChange, updatedTerms, updatedTermsTitle } from '../model/updatedTerms';
import { currentSession, setSession } from '../state/session';

vi.mock('@/shared/api/config', () => ({ USE_MOCKS: false, API_BASE: '/api' }));

const account = 'condiciones@example.test';
const OLD = '2026-09-27';
const accepted = (id: ConsentId, version = CONSENT_DOCUMENTS[id].version): ConsentRecord => ({ id, version, acceptedAt: '2026-11-10T09:00:00Z' });
const current = TERMS_STEP_CONSENTS.map(id => accepted(id));
/** Documento caducado tal como lo dice el servidor: la versión vigente y la última que aceptó la cuenta. */
const outdated = (id: string, version = CONSENT_DOCUMENTS[id as ConsentId]?.version) => ({ id, version, acceptedVersion: OLD });
const PROFILE = 'Completa primero los datos de tu cuenta para conectar Google.';
const refusal = (list?: unknown) => new ApiError(403, { error: 'profile_required', message: PROFILE, ...(list === undefined ? {} : { outdated: list }) });
const sent = (...ids: ConsentId[]) => ({ consents: ids.map(id => ({ id, version: CONSENT_DOCUMENTS[id].version })) });

/** Título que el bloque da a quien lo enmarca (la tarjeta lo pone encima y en su cabecera). */
const titled = vi.fn();
function mount(consents: ConsentRecord[], rejected?: unknown, disabled = false) {
  setSession(parseSession({ authenticated: true, email: account, account: { provider: 'google' }, profileComplete: true, ageConfirmedAdult: true, consents }));
  const done = vi.fn();
  render(<QueryClientProvider client={queryClient}><UpdatedTerms refusal={rejected} disabled={disabled} onAccepted={done} onTitle={titled} /></QueryClientProvider>);
  return done;
}
beforeEach(() => { queryClient.clear(); titled.mockClear(); });
afterEach(() => { queryClient.clear(); vi.restoreAllMocks(); });

describe('qué se pide', () => {
  it('los documentos que el servidor da por caducados, en el orden del alta', () => {
    expect(updatedTerms(refusal([outdated('privacy'), outdated('terms')]), [])).toEqual(['terms', 'privacy']);
    expect(updatedTerms(refusal([outdated('ai-third-party')]), [])).toEqual(['ai-third-party']);
    // Manda el servidor, aunque la sesión guardada diga otra cosa.
    expect(updatedTerms(refusal([outdated('privacy')]), current)).toEqual(['privacy']);
  });

  it('si el servidor no los dice, los que la cuenta no tiene aceptados en su versión vigente', () => {
    const old = [accepted('terms', OLD), accepted('privacy'), accepted('ai-third-party')];
    for (const rejected of [undefined, refusal(), refusal('terms'), new TypeError('Failed to fetch')]) expect(updatedTerms(rejected, old)).toEqual(['terms']);
    expect(updatedTerms(undefined, [])).toEqual(['terms', 'privacy', 'ai-third-party']);
  });

  it('no enseña a medias lo que no conoce: pide recargar', () => {
    // Un documento o una versión que esta copia de la web no tiene.
    expect(updatedTerms(refusal([outdated('terms'), outdated('cookies', '2027-01-01')]), [])).toBe('reload');
    expect(updatedTerms(refusal([outdated('terms', '2027-01-01')]), [])).toBe('reload');
    expect(updatedTerms(refusal([outdated('chatgpt-plan')]), [])).toBe('reload');
    expect(updatedTerms(refusal(['terms']), [])).toBe('reload');
    // Todo aceptado según esta copia y el servidor no dice qué falta.
    expect(updatedTerms(undefined, current)).toBe('reload');
  });

  it('si el servidor dice que no hay documentos caducados, lo que falta no son condiciones', () => {
    expect(updatedTerms(refusal([]), [])).toBe('profile');
  });

  it('el título casa con lo que se pide: condiciones (también si hay que recargar) o datos de la cuenta', () => {
    expect(updatedTermsTitle(['terms'])).toBe('Condiciones actualizadas');
    expect(updatedTermsTitle(['terms', 'privacy', 'ai-third-party'])).toBe('Condiciones actualizadas');
    expect(updatedTermsTitle('reload')).toBe('Condiciones actualizadas');
    expect(updatedTermsTitle('profile')).toBe('Completa los datos de tu cuenta');
  });

  it('la línea de qué cambió es la de Legal para la versión vigente; la cláusula de IA no lleva línea', () => {
    expect(CONSENT_DOCUMENTS.terms.version).toBe('2026-12-04');
    expect(termsChange('terms')).toBe('Ahora, para crear algo que gasta, solo cuenta tu clic en «Crear»: escribir «sí» ya no crea ni gasta.');
    expect(CONSENT_DOCUMENTS.privacy.version).toBe('2026-11-09');
    expect(termsChange('privacy')).toBe('Es una actualización de versión; no cambia qué datos recogemos ni cómo los tratamos.');
    expect(termsChange('ai-third-party')).toBeNull();
  });
});

it('pide solo los documentos cambiados, sin marcar, con su enlace y su línea; envía solo lo marcado y avisa al terminar', async () => {
  const post = vi.spyOn(api, 'post').mockResolvedValue({ consents: [accepted('terms', OLD), accepted('privacy', OLD), ...current], outdated: [] });
  const done = mount([accepted('terms', OLD), accepted('privacy', OLD), accepted('ai-third-party')], refusal([outdated('terms'), outdated('privacy')]));
  // La línea es neutra: no da por hecho que el cliente estuviera preparando su proyecto.
  expect(screen.getByRole('status')).toHaveTextContent(/^Para continuar, revisa y acepta la última versión\.$/);
  expect(titled).toHaveBeenLastCalledWith('Condiciones actualizadas');
  // El texto del servidor para el alta no se enseña cuando lo que falta son documentos.
  expect(screen.queryByText(PROFILE)).not.toBeInTheDocument();
  const boxes = screen.getAllByRole('checkbox');
  expect(boxes).toHaveLength(2);
  const [terms, privacy] = boxes;
  expect(terms).toHaveAccessibleName('Acepto las Condiciones del servicio de Uonify.');
  expect(terms).toHaveAccessibleDescription('Ahora, para crear algo que gasta, solo cuenta tu clic en «Crear»: escribir «sí» ya no crea ni gasta.');
  expect(privacy).toHaveAccessibleName('He leído la Política de privacidad.');
  expect(privacy).toHaveAccessibleDescription('Es una actualización de versión; no cambia qué datos recogemos ni cómo los tratamos.');
  expect(screen.getByRole('link', { name: 'Condiciones del servicio' })).toHaveAttribute('href', '/terminos');
  expect(screen.getByRole('link', { name: 'Política de privacidad' })).toHaveAttribute('href', '/privacidad');
  for (const link of screen.getAllByRole('link')) expect(link).toHaveAttribute('target', '_blank');
  expect(screen.queryByText(/Modelos de IA de terceros/)).not.toBeInTheDocument();
  // Nada viene marcado y el botón no se activa hasta que el cliente marca todas.
  const button = screen.getByRole('button', { name: 'Aceptar y continuar' });
  for (const box of boxes) expect(box).not.toBeChecked();
  expect(button).toBeDisabled();
  await userEvent.click(terms);
  expect(button).toBeDisabled();
  await userEvent.click(privacy);
  expect(button).toBeEnabled();
  await userEvent.click(privacy);
  expect(button).toBeDisabled();
  expect(post).not.toHaveBeenCalled();
  await userEvent.click(privacy);
  await userEvent.click(button);
  await waitFor(() => expect(done).toHaveBeenCalledOnce());
  // La cláusula de IA no había cambiado: no se envía ni se acepta de nuevo.
  expect(post).toHaveBeenCalledOnce();
  expect(post).toHaveBeenCalledWith('/onboarding/terms', sent('terms', 'privacy'), expect.anything());
  // La sesión queda con lo que el servidor ha confirmado.
  expect(currentSession().consents).toHaveLength(5);
  expect(currentSession().profileReady).toBe(true);
});

it('sin lista del servidor pide lo que a la cuenta le falta en su versión vigente', async () => {
  const post = vi.spyOn(api, 'post').mockResolvedValue({ consents: [accepted('terms', OLD), ...current], outdated: [] });
  const done = mount([accepted('terms', OLD), accepted('privacy'), accepted('ai-third-party')]);
  expect(screen.getByRole('status')).toHaveTextContent('Para continuar, revisa y acepta la última versión.');
  await userEvent.click(screen.getByRole('checkbox'));
  await userEvent.click(screen.getByRole('button', { name: 'Aceptar y continuar' }));
  await waitFor(() => expect(done).toHaveBeenCalledOnce());
  expect(post).toHaveBeenCalledWith('/onboarding/terms', sent('terms'), expect.anything());
});

it('con la cláusula de IA cambiada la enseña entera junto a su casilla, como en el alta', () => {
  mount(current, refusal([outdated('ai-third-party')]));
  expect(screen.getByRole('status')).toHaveTextContent('Para continuar, revisa y acepta la última versión.');
  const box = screen.getByRole('checkbox', { name: 'Acepto la cláusula «Modelos de IA de terceros».' });
  expect(box).not.toBeChecked();
  expect(document.getElementById(box.getAttribute('aria-describedby') ?? '')).toHaveTextContent(AI_CLAUSE_TEXT);
  expect(screen.getAllByRole('checkbox')).toHaveLength(1);
});

it('si el servidor pide un documento más, añade su casilla sin marcar y no da nada por aceptado', async () => {
  const old = [accepted('terms', OLD), accepted('privacy', OLD), accepted('ai-third-party')];
  const post = vi.spyOn(api, 'post').mockRejectedValueOnce(new ApiError(409, { error: 'consent_required', message: 'Acepta los documentos que han cambiado para continuar.', outdated: [outdated('terms'), outdated('privacy')] }));
  const done = mount(old, refusal([outdated('terms')]));
  await userEvent.click(screen.getByRole('checkbox'));
  await userEvent.click(screen.getByRole('button', { name: 'Aceptar y continuar' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Acepta los documentos que han cambiado para continuar.');
  const [terms, privacy] = screen.getAllByRole('checkbox');
  expect(terms).toBeChecked();
  expect(privacy).toHaveAccessibleName('He leído la Política de privacidad.');
  expect(privacy).not.toBeChecked();
  expect(screen.getByRole('button', { name: 'Aceptar y continuar' })).toBeDisabled();
  expect(post).toHaveBeenCalledOnce();
  expect(done).not.toHaveBeenCalled();
  expect(currentSession().consents).toEqual(old);
});

it('si el servidor rechaza la versión o no confirma el guardado, lo dice y no da nada por aceptado', async () => {
  const old = [accepted('terms', OLD), accepted('privacy'), accepted('ai-third-party')];
  const post = vi.spyOn(api, 'post')
    .mockRejectedValueOnce(new ApiError(409, { error: 'consent_version', message: 'Las condiciones han cambiado. Recarga la página para revisarlas.' }))
    .mockResolvedValueOnce({ consents: old, outdated: [outdated('terms')] });
  const done = mount(old);
  await userEvent.click(screen.getByRole('checkbox'));
  await userEvent.click(screen.getByRole('button', { name: 'Aceptar y continuar' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Las condiciones han cambiado. Recarga la página para revisarlas.');
  // La casilla sigue como la dejó el cliente y puede reintentar.
  expect(screen.getByRole('checkbox')).toBeChecked();
  await userEvent.click(screen.getByRole('button', { name: 'Aceptar y continuar' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('No se ha confirmado el guardado. Inténtalo de nuevo.');
  expect(post).toHaveBeenCalledTimes(2);
  expect(done).not.toHaveBeenCalled();
  expect(currentSession().consents).toEqual(old);
});

it('si la web no puede enseñar fielmente qué ha cambiado, no inventa casillas: pide recargar', () => {
  const post = vi.spyOn(api, 'post');
  mount(current);
  expect(screen.getByRole('status')).toHaveTextContent(UPDATED_TERMS_RELOAD);
  expect(titled).toHaveBeenLastCalledWith('Condiciones actualizadas');
  expect(screen.queryByRole('checkbox')).not.toBeInTheDocument();
  expect(screen.queryByRole('button')).not.toBeInTheDocument();
  expect(post).not.toHaveBeenCalled();
});

it('si lo que falta no son condiciones, lleva su propio título, enseña lo que dice el servidor y ninguna casilla', () => {
  mount(current, refusal([]));
  expect(titled).toHaveBeenLastCalledWith('Completa los datos de tu cuenta');
  expect(titled).not.toHaveBeenCalledWith('Condiciones actualizadas');
  expect(screen.getByRole('status')).toHaveTextContent(PROFILE);
  expect(screen.queryByRole('checkbox')).not.toBeInTheDocument();
  expect(screen.queryByRole('button')).not.toBeInTheDocument();
});

it('deshabilitada no deja marcar ni aceptar', () => {
  mount([], undefined, true);
  expect(screen.getAllByRole('checkbox')).toHaveLength(3);
  for (const box of screen.getAllByRole('checkbox')) expect(box).toBeDisabled();
  expect(screen.getByRole('button', { name: 'Aceptar y continuar' })).toBeDisabled();
});

it('si el guardado no responde a tiempo, lo dice en español y deja reintentar', async () => {
  // Lo que da el navegador cuando vence el límite de tiempo: un Error con nombre «TimeoutError» y el texto en inglés.
  const post = vi.spyOn(api, 'post').mockRejectedValueOnce(Object.assign(new Error('signal timed out'), { name: 'TimeoutError' }));
  const done = mount([accepted('terms', OLD), ...current.filter(item => item.id !== 'terms')], refusal([outdated('terms')]));
  await userEvent.click(screen.getByRole('checkbox'));
  await userEvent.click(screen.getByRole('button', { name: 'Aceptar y continuar' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('No se ha podido completar. Inténtalo de nuevo.');
  expect(screen.queryByText(/timed out/)).not.toBeInTheDocument();
  expect(screen.getByRole('checkbox')).toBeChecked();
  expect(screen.getByRole('button', { name: 'Aceptar y continuar' })).toBeEnabled();
  expect(post).toHaveBeenCalledTimes(1);
  expect(done).not.toHaveBeenCalled();
});
