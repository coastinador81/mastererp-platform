import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { ApiError } from '@/shared/api/client';
import type { EstudioElement, EstudioElementsClient } from '../api/estudioElements';
import { EstudioElementsView } from '../components/views/EstudioElementsView';
import { ESTUDIO_PHOTO_NOTES } from '../components/views/EstudioElementViewer';
import { resetWorkspaceStore } from '../hooks/workspaceStore';

// Fotos de los elementos del Estudio, solo para verlas: la portada de cada tarjeta y la ficha que se abre con ella.
// Las fotos viven en el Google Cloud del cliente; aquí el cliente HTTP es un doble.
const identity = vi.hoisted(() => ({ email: 'seller@example.test' }));
vi.mock('@/shared/api/config', () => ({ USE_MOCKS: false, API_BASE: '/api', apiUrl: (path: string) => `/api${path}` }));
vi.mock('@/modules/auth', () => ({ currentAccountEmail: () => identity.email,
  useSession: () => ({ status: 'ready', user: { email: identity.email } }) }));

const el = (id: string, type: EstudioElement['type'], name: string, photoCount = 1): EstudioElement => ({ id, type, name, photoCount });
const ANA = el('3f1d2c4b-5a6e-4f70-8a9b-0c1d2e3f4a5b', 'character', 'Ana', 3);
const LAMPARA = el('7c6b5a49-3827-4165-8a43-2b1c0d9e8f7a', 'product', 'Lámpara de mesa', 1);
const VACIO = el('1a2b3c4d-5e6f-4a70-8b9c-0d1e2f3a4b5c', 'place', 'Salón', 0);
const thumb = (element: EstudioElement, position = 0) => `/api/uony/estudio/elements/${element.id}/photos/${position}?variant=thumb`;
const refused = (status: number, error: string) => new ApiError(status, { error, message: 'Motivo del servidor.' });

function fakeClient(elements: EstudioElement[]) {
  const client: EstudioElementsClient = {
    list: vi.fn(async () => [...elements]),
    create: vi.fn(),
    photo: vi.fn(async () => new Blob(['foto'], { type: 'image/jpeg' })),
  };
  return client;
}

const tree = (client: EstudioElementsClient) => <MemoryRouter initialEntries={['/espacio/estudio/elementos']}><EstudioElementsView elementsClient={client} /></MemoryRouter>;
const card = (element: EstudioElement) => screen.findByRole('button', { name: new RegExp(`^${element.name}`) });
const cover = (button: HTMLElement) => button.querySelector('img');

beforeEach(() => {
  resetWorkspaceStore();
  identity.email = 'seller@example.test';
  let n = 0;
  URL.createObjectURL = vi.fn(() => `blob:foto-${++n}`);
  URL.revokeObjectURL = vi.fn();
});

it('cada tarjeta lleva de portada la miniatura de su primera foto; si no se puede ver, queda su inicial o su icono', async () => {
  render(tree(fakeClient([ANA, LAMPARA, VACIO])));
  const ana = await card(ANA);
  // Mientras llega se ve la inicial; la dirección solo lleva el id del elemento y la posición.
  expect(cover(ana)).toHaveAttribute('src', thumb(ANA));
  expect(cover(ana)).toHaveAttribute('loading', 'lazy');
  expect(cover(ana)).toHaveAttribute('alt', '');
  expect(cover(ana)).not.toHaveClass('is-shown');
  expect(within(ana).getByText('A')).toBeInTheDocument();
  fireEvent.load(cover(ana)!);
  expect(cover(ana)).toHaveClass('is-shown');
  expect(within(ana).queryByText('A')).not.toBeInTheDocument();
  // Google Cloud sin conectar, cuenta sin la función o fallo al leer: sin aviso, la tarjeta queda como antes.
  const lampara = await card(LAMPARA);
  fireEvent.error(cover(lampara)!);
  expect(cover(lampara)).toBeNull();
  expect(lampara.querySelector('svg')).not.toBeNull();
  expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  // Sin fotos no se pide ninguna.
  expect(cover(await card(VACIO))).toBeNull();
});

it('la tarjeta se abre con el teclado y enseña el nombre, el tipo y sus fotos, una grande cada vez', async () => {
  const client = fakeClient([ANA]);
  render(tree(client));
  const user = userEvent.setup();
  const ana = await card(ANA);
  expect(ana).toHaveAccessibleName('Ana Personaje · 3 fotos');
  ana.focus();
  await user.keyboard('{Enter}');
  const dialog = await screen.findByRole('dialog', { name: 'Ana' });
  expect(within(dialog).getByText('Personaje · 3 fotos')).toBeInTheDocument();
  expect(await within(dialog).findByRole('img', { name: 'Foto 1 de Ana' })).toHaveAttribute('src', 'blob:foto-1');
  expect(client.photo).toHaveBeenCalledWith(ANA.id, 0, expect.any(AbortSignal));
  // Con varias fotos, la tira deja elegir cuál se ve; sus miniaturas son las mismas direcciones opacas.
  const strip = within(dialog).getByRole('list', { name: 'Fotos de Ana' });
  const choices = within(strip).getAllByRole('button');
  expect(choices.map(choice => choice.getAttribute('aria-label'))).toEqual(['Foto 1', 'Foto 2', 'Foto 3']);
  expect(choices.map(choice => choice.getAttribute('aria-pressed'))).toEqual(['true', 'false', 'false']);
  expect(choices.map(choice => choice.querySelector('img')?.getAttribute('src'))).toEqual([thumb(ANA, 0), thumb(ANA, 1), thumb(ANA, 2)]);
  await user.click(choices[1]);
  expect(await within(dialog).findByRole('img', { name: 'Foto 2 de Ana' })).toHaveAttribute('src', 'blob:foto-2');
  expect(client.photo).toHaveBeenLastCalledWith(ANA.id, 1, expect.any(AbortSignal));
  expect(choices[1]).toHaveAttribute('aria-pressed', 'true');
  // La foto anterior se libera al cambiar.
  expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:foto-1');
  // Solo se ve: ni editar ni borrar.
  expect(within(dialog).queryByRole('button', { name: /editar|borrar|eliminar|añadir|quitar/i })).not.toBeInTheDocument();
  expect(within(dialog).queryByRole('textbox')).not.toBeInTheDocument();
  // Escape cierra, devuelve el foco a la tarjeta y no deja ninguna foto en memoria.
  await user.keyboard('{Escape}');
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  expect(ana).toHaveFocus();
  expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:foto-2');
});

it('con una sola foto no hay tira, y si una miniatura de la tira no se ve queda su número', async () => {
  const client = fakeClient([LAMPARA, ANA]);
  render(tree(client));
  const user = userEvent.setup();
  await user.click(await card(LAMPARA));
  const single = await screen.findByRole('dialog', { name: 'Lámpara de mesa' });
  expect(within(single).getByText('Producto u objeto · 1 foto')).toBeInTheDocument();
  expect(await within(single).findByRole('img', { name: 'Foto 1 de Lámpara de mesa' })).toBeInTheDocument();
  expect(within(single).queryByRole('list')).not.toBeInTheDocument();
  await user.click(within(single).getByRole('button', { name: 'Cerrar' }));
  await user.click(await card(ANA));
  const several = await screen.findByRole('dialog', { name: 'Ana' });
  const third = within(several).getByRole('button', { name: 'Foto 3' });
  fireEvent.error(third.querySelector('img')!);
  expect(third.querySelector('img')).toBeNull();
  expect(third).toHaveTextContent('3');
});

it('mientras llega la foto lo dice y, si se cierra antes, la lectura se cancela', async () => {
  const client = fakeClient([ANA]);
  vi.mocked(client.photo).mockImplementation(() => new Promise(() => {}));
  render(tree(client));
  const user = userEvent.setup();
  await user.click(await card(ANA));
  const dialog = await screen.findByRole('dialog', { name: 'Ana' });
  expect(within(dialog).getByRole('status')).toHaveTextContent('Cargando la foto…');
  const signal = vi.mocked(client.photo).mock.calls[0][2]!;
  expect(signal.aborted).toBe(false);
  await user.click(within(dialog).getByRole('button', { name: 'Cerrar' }));
  expect(signal.aborted).toBe(true);
  expect(URL.createObjectURL).not.toHaveBeenCalled();
});

it.each([
  { caso: 'Google Cloud sin conectar es un paso pendiente, no un fallo', error: refused(409, 'cloud_not_ready'), role: 'status', note: ESTUDIO_PHOTO_NOTES.cloud },
  { caso: 'una cuenta sin la función lo dice sin alarma', error: refused(403, 'pilot_only'), role: 'status', note: ESTUDIO_PHOTO_NOTES.pilot },
  { caso: 'una foto que ya no existe lo dice', error: refused(404, 'photo_not_found'), role: 'alert', note: ESTUDIO_PHOTO_NOTES.missing },
])('si la foto no se puede ver: $caso', async ({ error, role, note }) => {
  const client = fakeClient([ANA]);
  vi.mocked(client.photo).mockRejectedValue(error);
  render(tree(client));
  await userEvent.click(await card(ANA));
  const dialog = await screen.findByRole('dialog', { name: 'Ana' });
  expect(await within(dialog).findByRole(role)).toHaveTextContent(note);
  // Nunca el texto ni el código del servidor, y sin botón de reintento: repetir no lo arregla.
  expect(within(dialog).queryByText(/Motivo del servidor|cloud_not_ready|pilot_only|photo_not_found/)).not.toBeInTheDocument();
  expect(within(dialog).queryByRole('button', { name: 'Reintentar' })).not.toBeInTheDocument();
  expect(within(dialog).queryByRole('img', { name: /Foto 1 de Ana/ })).not.toBeInTheDocument();
  expect(within(dialog).getByText('Personaje · 3 fotos')).toBeInTheDocument();
});

it('un fallo pasajero al leer la foto deja reintentar', async () => {
  const client = fakeClient([ANA]);
  vi.mocked(client.photo).mockRejectedValueOnce(refused(503, 'photo_unavailable'));
  render(tree(client));
  const user = userEvent.setup();
  await user.click(await card(ANA));
  const dialog = await screen.findByRole('dialog', { name: 'Ana' });
  expect(await within(dialog).findByRole('alert')).toHaveTextContent(ESTUDIO_PHOTO_NOTES.unavailable);
  await user.click(within(dialog).getByRole('button', { name: 'Reintentar' }));
  expect(await within(dialog).findByRole('img', { name: 'Foto 1 de Ana' })).toHaveAttribute('src', 'blob:foto-1');
  expect(client.photo).toHaveBeenCalledTimes(2);
  expect(within(dialog).queryByRole('alert')).not.toBeInTheDocument();
});

it('si la sesión cambia de cuenta, la ficha se cierra y la foto de la cuenta anterior se libera', async () => {
  const client = fakeClient([ANA]);
  vi.mocked(client.list).mockResolvedValueOnce([ANA]).mockResolvedValueOnce([]);
  const view = render(tree(client));
  await userEvent.click(await card(ANA));
  const dialog = await screen.findByRole('dialog', { name: 'Ana' });
  expect(await within(dialog).findByRole('img', { name: 'Foto 1 de Ana' })).toBeInTheDocument();
  identity.email = 'otra@example.test';
  view.rerender(tree(client));
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:foto-1');
  expect(screen.queryByText('Ana')).not.toBeInTheDocument();
});
