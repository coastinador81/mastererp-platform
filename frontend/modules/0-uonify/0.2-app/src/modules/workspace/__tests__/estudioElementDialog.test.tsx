import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { ApiError } from '@/shared/api/client';
import type { EstudioElement, EstudioElementsClient } from '../api/estudioElements';
import { EstudioElementsView } from '../components/views/EstudioElementsView';
import { EstudioView } from '../components/views/EstudioView';
import { resetWorkspaceStore } from '../hooks/workspaceStore';

// Elementos del Estudio, paso 4.1: tarjeta de la Biblioteca, vista con pestañas y diálogo «Nuevo elemento».
// Guardar un elemento sube fotos al Google Cloud del cliente y no cobra: aquí el cliente HTTP es un doble.
vi.mock('@/shared/api/config', () => ({ USE_MOCKS: false, API_BASE: '/api', apiUrl: (path: string) => `/api${path}` }));
vi.mock('@/modules/auth', () => ({ currentAccountEmail: () => 'seller@example.test',
  useSession: () => ({ status: 'ready', user: { email: 'seller@example.test' } }) }));

const el = (id: string, type: EstudioElement['type'], name: string, photoCount = 1): EstudioElement => ({ id, type, name, photoCount });
const ANA = el('3f1d2c4b-5a6e-4f70-8a9b-0c1d2e3f4a5b', 'character', 'Ana', 3);
const LAMPARA = el('7c6b5a49-3827-4165-8a43-2b1c0d9e8f7a', 'product', 'Lámpara de mesa', 2);
const SALON = el('1a2b3c4d-5e6f-4a70-8b9c-0d1e2f3a4b5c', 'place', 'Salón', 3);
const photo = (name = 'salon.jpg', type = 'image/jpeg', size = 2048) => new File([new Uint8Array(size)], name, { type });

function fakeClient(initial: EstudioElement[]) {
  let stored = [...initial];
  const client: EstudioElementsClient = {
    list: vi.fn(async () => [...stored]),
    create: vi.fn(async draft => {
      const created = el('9a8b7c6d-5e4f-4a3b-8c2d-1e0f9a8b7c6d', draft.type!, draft.name.trim(), draft.files.length);
      stored = [...stored, created];
      return created;
    }),
    photo: vi.fn(async () => new Blob(['foto'], { type: 'image/jpeg' })),
  };
  return client;
}

const fileInput = () => document.querySelector<HTMLInputElement>('input[type="file"]')!;

beforeEach(() => {
  resetWorkspaceStore();
  let n = 0;
  URL.createObjectURL = vi.fn(() => `blob:foto-${++n}`);
  URL.revokeObjectURL = vi.fn();
});

function mountElements(client: EstudioElementsClient) {
  return render(<MemoryRouter initialEntries={['/espacio/estudio/elementos']}><EstudioElementsView elementsClient={client} /></MemoryRouter>);
}

it('la vista enseña las pestañas con su contador, las tarjetas con tipo y fotos, y filtra por tipo', async () => {
  mountElements(fakeClient([SALON, ANA, LAMPARA]));
  const panel = await screen.findByRole('tabpanel');
  await within(panel).findByText('Ana');
  expect(screen.getByRole('heading', { level: 2, name: 'Elementos' })).toBeInTheDocument();
  expect(screen.getByRole('tab', { name: 'Todos 3' })).toHaveAttribute('aria-selected', 'true');
  expect(screen.getByRole('tab', { name: 'Personajes 1' })).toBeInTheDocument();
  expect(screen.queryByRole('tab', { name: /Estilos/ })).not.toBeInTheDocument();
  expect(within(panel).getByText('@Ana')).toBeInTheDocument();
  expect(within(panel).getByText('Personaje · 3 fotos')).toBeInTheDocument();
  expect(within(panel).getByText('Producto u objeto · 2 fotos')).toBeInTheDocument();
  expect(within(panel).queryByText(/piezas|con voz/)).not.toBeInTheDocument();
  const user = userEvent.setup();
  await user.click(screen.getByRole('tab', { name: 'Lugares 1' }));
  expect(within(screen.getByRole('tabpanel')).queryByText('Ana')).not.toBeInTheDocument();
  expect(within(screen.getByRole('tabpanel')).getByText('Salón')).toBeInTheDocument();
  // La tarjeta de la Biblioteca enseña hasta cuatro y lleva a la vista.
  const card = within(screen.getByRole('complementary', { name: 'Biblioteca' })).getByRole('region', { name: 'Elementos' });
  expect(within(card).getByRole('link', { name: 'Ver todos' })).toHaveAttribute('href', '/espacio/estudio/elementos');
  expect(within(card).getByText('Lámpara de mesa')).toBeInTheDocument();
});

it('sin elementos, lo dice claro', async () => {
  mountElements(fakeClient([]));
  expect(await screen.findByRole('heading', { name: 'Aún no tienes elementos' })).toBeInTheDocument();
  expect(screen.getByText('Se crean con tus fotos. El parecido se cuida en cada escena, aunque no siempre es perfecto.')).toBeInTheDocument();
});

it('el diálogo valida en el cliente antes de enviar nada', async () => {
  const client = fakeClient([]);
  mountElements(client);
  const user = userEvent.setup({ applyAccept: false });
  await user.click(await screen.findByRole('button', { name: 'Nuevo elemento' }));
  const dialog = screen.getAllByRole('dialog')[0];
  expect(within(dialog).getByText('Lo podrás usar en cualquier pieza por su nombre.')).toBeInTheDocument();
  // Paso 5 (15-12-2026): Drive y la ficha ya se ofrecen; «genéralo con Uony» y la voz aún no.
  expect(within(dialog).getByRole('button', { name: 'Desde Drive' })).toBeInTheDocument();
  expect(within(dialog).getByRole('button', { name: 'Fotos de la ficha' })).toBeInTheDocument();
  expect(within(dialog).queryByText(/voz|Uony/)).not.toBeInTheDocument();
  await user.click(within(dialog).getByRole('button', { name: 'Guardar elemento' }));
  expect(within(dialog).getByText('Elige qué tipo de elemento es.')).toBeInTheDocument();
  expect(within(dialog).getByText('Ponle un nombre: así lo reconocerá Uony.')).toBeInTheDocument();
  expect(within(dialog).getByText('Sube al menos una foto.')).toBeInTheDocument();
  expect(within(dialog).getByLabelText('Nombre')).toHaveAttribute('aria-invalid', 'true');
  // Formato y tamaño se comprueban al elegir: la foto mala no entra.
  await user.upload(fileInput(), [photo('luz.webp', 'image/webp')]);
  expect(within(dialog).getByText('«luz.webp» no es una foto JPG o PNG.')).toBeInTheDocument();
  await user.upload(fileInput(), [photo('grande.jpg', 'image/jpeg', 10 * 1024 * 1024 + 1)]);
  expect(within(dialog).getByText(/pesa demasiado/)).toBeInTheDocument();
  // Como máximo tres: la cuarta se queda fuera y «Subir» se desactiva.
  await user.upload(fileInput(), [photo('1.jpg'), photo('2.jpg'), photo('3.png', 'image/png'), photo('4.jpg')]);
  expect(within(dialog).getAllByRole('img')).toHaveLength(3);
  expect(within(dialog).getByText(/Como máximo 3 fotos/)).toBeInTheDocument();
  expect(within(dialog).getByRole('button', { name: 'Subir' })).toBeDisabled();
  await user.click(within(dialog).getByRole('button', { name: 'Quitar la foto 2' }));
  expect(within(dialog).getAllByRole('img')).toHaveLength(2);
  expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:foto-2');
  // Personaje: aviso de que, de momento, solo inventados.
  await user.click(within(dialog).getByRole('button', { name: 'Personaje' }));
  expect(within(dialog).getByText('Para usar a una persona real necesitas su permiso. Solo personas adultas.')).toBeInTheDocument();
  expect(client.create).not.toHaveBeenCalled();
  await user.keyboard('{Escape}');
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
});

it('guarda con el tipo, el nombre y las fotos, cierra, refresca y abre la pestaña del tipo creado', async () => {
  const client = fakeClient([ANA]);
  mountElements(client);
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', { name: 'Nuevo elemento' }));
  const dialog = screen.getAllByRole('dialog')[0];
  await user.click(within(dialog).getByRole('button', { name: 'Lugar' }));
  expect(within(dialog).getByRole('button', { name: 'Lugar' })).toHaveAttribute('aria-pressed', 'true');
  await user.type(within(dialog).getByLabelText('Nombre'), 'Salón');
  const files = [photo('a.jpg'), photo('b.png', 'image/png')];
  await user.upload(fileInput(), files);
  await user.click(within(dialog).getByRole('button', { name: 'Guardar elemento' }));
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  expect(client.create).toHaveBeenCalledWith({ type: 'place', name: 'Salón', files }, expect.any(AbortSignal));
  expect(screen.getByRole('tab', { name: 'Lugares 1' })).toHaveAttribute('aria-selected', 'true');
  expect(await within(screen.getByRole('tabpanel')).findByText('Lugar · 2 fotos')).toBeInTheDocument();
  expect(client.list).toHaveBeenCalledTimes(2);
});

it('enseña en llano el error del servidor junto al campo o arriba, y deja reintentar', async () => {
  const client = fakeClient([]);
  vi.mocked(client.create)
    .mockRejectedValueOnce(new ApiError(409, { error: 'element_name_taken', message: 'interno' }))
    .mockRejectedValueOnce(new ApiError(409, { error: 'cloud_not_ready', message: 'interno' }));
  mountElements(client);
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', { name: 'Nuevo elemento' }));
  const dialog = screen.getAllByRole('dialog')[0];
  await user.click(within(dialog).getByRole('button', { name: 'Lugar' }));
  await user.type(within(dialog).getByLabelText('Nombre'), 'Luz cálida');
  await user.upload(fileInput(), [photo()]);
  await user.click(within(dialog).getByRole('button', { name: 'Guardar elemento' }));
  expect(await within(dialog).findByText('Ya tienes un elemento con ese nombre. Elige otro.')).toBeInTheDocument();
  await user.click(within(dialog).getByRole('button', { name: 'Guardar elemento' }));
  expect(await within(dialog).findByRole('alert')).toHaveTextContent('conecta antes tu Google Cloud');
  expect(screen.queryByText('interno')).not.toBeInTheDocument();
});

it('en la pantalla principal, la tarjeta de la Biblioteca abre el mismo diálogo', async () => {
  const client = fakeClient([ANA, LAMPARA, SALON]);
  render(<MemoryRouter initialEntries={['/espacio/estudio']}><EstudioView elementsClient={client} /></MemoryRouter>);
  const card = await screen.findByRole('region', { name: 'Elementos' });
  expect(await within(card).findByText('Ana')).toBeInTheDocument();
  expect(screen.getByText('0 piezas · 3 elementos')).toBeInTheDocument();
  await userEvent.setup().click(within(card).getByRole('button', { name: 'Nuevo' }));
  expect(screen.getAllByRole('dialog')[0]).toHaveAccessibleName('Nuevo elemento');
});
