import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import type { ClipQuoteJob, EstudioClipClient } from '../api/estudioClip';
import type { EstudioCard } from '../model/estudioCard';

const variants = vi.fn();
vi.mock('../api/estudioVariants', () => ({ getPieceVariants: (...a: unknown[]) => variants(...a) }));

import { ConversationClipVersions } from '../components/ConversationClipVersions';

// x2–x4 (boceto v3): cada versión es una cotización propia y «Crear las N» autoriza cada una con el mismo clic.
const Q1 = '3f1d2c4b-5a6e-4f70-8a9b-0c1d2e3f4a51';
const Q2 = '3f1d2c4b-5a6e-4f70-8a9b-0c1d2e3f4a52';
const Q3 = '3f1d2c4b-5a6e-4f70-8a9b-0c1d2e3f4a53';
const THREAD = 'estudio-clip:thread-1733000000000-ab12';
const plan: EstudioCard = { kind: 'plan', threadId: THREAD, title: 'Reloj en la muñeca',
  meta: { format: 'Imagen', aspect: '16:9', resolution: '1K', engineLabel: 'Imagen con IA de Google' },
  maxEur: '0.09', payer: 'customer_google_project', quoteId: Q1 };

function client(): EstudioClipClient {
  return {
    quote: vi.fn(), status: vi.fn(), latest: vi.fn(),
    authorize: vi.fn(async () => new Promise<never>(() => {})),
    confirm: vi.fn(),
    quoteJob: vi.fn(async (_thread: string, quoteId: string): Promise<ClipQuoteJob> => ({ quoteId, status: 'quoted' })),
    preview: vi.fn(),
  } as unknown as EstudioClipClient;
}

afterEach(() => { variants.mockReset(); });

it('sin versiones es la tarjeta de siempre, con su «Crear»', async () => {
  variants.mockResolvedValue([]);
  render(<ConversationClipVersions card={plan} quoteId={Q1} active last client={client()} />);
  await waitFor(() => expect(screen.getByRole('button', { name: 'Crear' })).toBeEnabled());
  expect(screen.queryByText(/Versión 1/)).not.toBeInTheDocument();
});

it('«Crear las 3» autoriza cada versión una vez, con el total de las tres', async () => {
  variants.mockResolvedValue([Q2, Q3]);
  const stub = client();
  render(<ConversationClipVersions card={plan} quoteId={Q1} active last client={stub} />);
  expect(await screen.findByText('Versión 3 de 3')).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Crear' })).not.toBeInTheDocument();
  const create = await screen.findByRole('button', { name: 'Crear las 3' });
  await waitFor(() => expect(create).toBeEnabled());
  expect(screen.getByText(/Como máximo ≈ 0,27 € las 3/)).toBeInTheDocument();
  fireEvent.click(create);
  await waitFor(() => expect(stub.authorize).toHaveBeenCalledTimes(3));
  expect((stub.authorize as ReturnType<typeof vi.fn>).mock.calls.map(call => call[1]).sort()).toEqual([Q1, Q2, Q3]);
  // Ya se están creando: no queda otro «Crear» que pueda autorizarlas dos veces.
  await waitFor(() => expect(screen.queryByRole('button', { name: /Crear/ })).not.toBeInTheDocument());
  expect(stub.authorize).toHaveBeenCalledTimes(3);
});

it('una tarjeta anterior enseña sus versiones sin «Crear»', async () => {
  variants.mockResolvedValue([Q2]);
  render(<ConversationClipVersions card={plan} quoteId={Q1} active={false} last={false} client={client()} />);
  expect(await screen.findByText('Versión 2 de 2')).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: /Crear/ })).not.toBeInTheDocument();
});
