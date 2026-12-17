import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import type { EstudioMontageClient, MontageStatus } from '../api/estudioMontage';
import { ConversationMontageCard, montageIdOf } from '../components/ConversationMontageCard';
import type { EstudioCard } from '../model/estudioCard';

// Tarjeta «Para montar» (11-12-2026): sin coste, «Montar» es el clic del cliente y el resultado va a su Drive.
const ID = '3f1d2c4b-5a6e-4f70-8a9b-0c1d2e3f4a5b';
const THREAD = 'estudio-clip:thread-1';
const card: EstudioCard = { kind: 'plan', threadId: THREAD, title: 'Anuncio del reloj',
  meta: { format: 'Montaje', scenes: 2, resolution: '720p', engineLabel: 'Montaje de Uonify' },
  scenes: [{ index: 1, title: 'Vídeo', subtitle: 'Pieza 1' }, { index: 2, title: 'Música', subtitle: 'Pieza 3' }],
  maxEur: '0', quoteId: ID };

function stub(reads: MontageStatus[], start: MontageStatus = { state: 'running' }): EstudioMontageClient {
  const queue = [...reads];
  return {
    status: vi.fn(async () => (queue.length > 1 ? queue.shift() : queue[0])!),
    start: vi.fn(async () => start),
  };
}

it('montageIdOf solo reconoce la tarjeta «Para montar» de este hilo', () => {
  expect(montageIdOf(card, THREAD)).toBe(ID);
  expect(montageIdOf(card, 'estudio-clip:otro')).toBeNull();
  expect(montageIdOf({ ...card, meta: { ...card.meta!, format: 'Vídeo rápido' } }, THREAD)).toBeNull();
});

it('muestra el plan sin coste y «Montar» arranca, sigue y reproduce desde su Drive', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const client = stub([{ state: 'plan' }, { state: 'running' }, { state: 'ready', fileId: 'drive-file-0123456789', seconds: 19 }]);
  render(<ConversationMontageCard card={card} montageId={ID} active client={client} />);
  await screen.findByText('Sin coste');
  fireEvent.click(await screen.findByRole('button', { name: 'Montar' }));
  await screen.findByText('Montando tu vídeo');
  expect(client.start).toHaveBeenCalledWith(ID, expect.anything());
  await vi.advanceTimersByTimeAsync(7000);
  await waitFor(() => expect(screen.getByLabelText('Resultado: Anuncio del reloj')).toBeTruthy());
  expect(screen.getByText(/Montaje · 19 s · 720p · Montaje de Uonify/)).toBeTruthy();
  vi.useRealTimers();
});

it('un fallo dice que no tiene coste y ofrece volver a montar', async () => {
  const client = stub([{ state: 'failed', message: 'No se pudo montar esta vez. No tiene coste; pídemelo de nuevo si quieres.' }]);
  render(<ConversationMontageCard card={card} montageId={ID} active client={client} />);
  await screen.findByText('No montado · sin coste');
  fireEvent.click(screen.getByRole('button', { name: 'Volver a montar' }));
  await waitFor(() => expect(client.start).toHaveBeenCalled());
});

it('el vídeo unido guardado en su Google Cloud se ve al momento, se descarga y abre su carpeta', async () => {
  const folder = 'https://console.cloud.google.com/storage/browser/b-cliente/montaje?project=p-1';
  const client = stub([{ state: 'ready', hasMedia: true, folderUrl: folder, seconds: 12.5 }]);
  const { container } = render(<ConversationMontageCard card={card} montageId={ID} active client={client} />);
  await screen.findByLabelText('Resultado: Anuncio del reloj');
  await waitFor(() => expect(container.querySelector('video')?.getAttribute('src')).toContain(`/uony/estudio/montages/${ID}/media`));
  expect(screen.getByRole('link', { name: /Descargar/ }).getAttribute('href')).toContain(`/montages/${ID}/media?download=1`);
  expect(screen.getByRole('link', { name: /Abrir carpeta en Cloud/ }).getAttribute('href')).toBe(folder);
  expect(screen.queryByText(/Drive puede tardar/)).toBeNull();
  expect(screen.queryByRole('button', { name: 'Publicar' })).toBeNull();
  expect(screen.getByText(/Montaje · 12,5 s · 720p/)).toBeTruthy();
});

it('dentro del proyecto el vídeo unido se descarga sin «Cambiar una escena»', async () => {
  const client = stub([{ state: 'ready', hasMedia: true, seconds: 8 }]);
  render(<ConversationMontageCard card={card} montageId={ID} active inProject client={client} />);
  await screen.findByRole('link', { name: /Descargar/ });
  expect(screen.queryByRole('button', { name: /Cambiar una escena/ })).toBeNull();
});
