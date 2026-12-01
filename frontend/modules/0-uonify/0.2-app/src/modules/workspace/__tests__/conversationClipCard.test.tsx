import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { api, ApiError } from '@/shared/api/client';
import type { ClipQuoteJob, EstudioClipClient } from '../api/estudioClip';
import { CHAT_CLIP_EXPIRED, CHAT_CLIP_FAILED, CHAT_CLIP_NO_VIDEO, CHAT_CLIP_STUCK,
  ConversationClipCard } from '../components/ConversationClipCard';
import { CHAT_CLIP_NOT_CHARGED, CHAT_CLIP_SLOW, CHAT_CLIP_UNKNOWN } from '../hooks/chatClip';
import { MAX_POLLS, POLL_MS } from '../hooks/estudioClip';
import type { EstudioCard } from '../model/estudioCard';

// «Crear» de la tarjeta del chat con el motor 090 (vídeo desde texto). El cliente HTTP es un stub del contrato del
// paso 5. Red interna: la prueba del dueño es por la interfaz real (dev.uonify.com).
const QUOTE = '3f1d2c4b-5a6e-4f70-8a9b-0c1d2e3f4a5b';
const JOB = '9a8b7c6d-5e4f-4a3b-8c2d-1e0f9a8b7c6d';
const SHA = 'a'.repeat(64);
const FILE = 'drive-file-0123456789';
const CLIP_THREAD = 'estudio-clip:thread-1733000000000-ab12';
const plan: EstudioCard = { kind: 'plan', threadId: CLIP_THREAD, title: 'Taza humeante al amanecer',
  meta: { format: 'Vídeo rápido', scenes: 1, durationSec: 8, aspect: '16:9', resolution: '720p', engineLabel: 'Vídeo con IA de Google' },
  scenes: [{ index: 1, title: 'Una taza de café humea junto a la ventana mientras sale el sol.' }],
  maxEur: '0.82', payer: 'customer_google_project', quoteId: QUOTE };
const quoted: ClipQuoteJob = { quoteId: QUOTE, status: 'quoted' };
const withJob = (status: ClipQuoteJob['status']): ClipQuoteJob => ({ quoteId: QUOTE, status, jobId: JOB });

/** Stub del contrato: cada lectura toma la siguiente respuesta de la cola y la última se repite. */
function stub(reads: Array<ClipQuoteJob | Error>, overrides: Partial<EstudioClipClient> = {}) {
  const queue = [...reads];
  return {
    quote: vi.fn(), status: vi.fn(), latest: vi.fn(),
    authorize: vi.fn(async () => ({ jobId: JOB, requestSha256: SHA, status: 'queued' as const })),
    confirm: vi.fn(async () => ({ status: 'confirmed' as const })),
    quoteJob: vi.fn(async () => {
      const next = (queue.length > 1 ? queue.shift() : queue[0])!;
      if (next instanceof Error) throw next;
      return next;
    }),
    preview: vi.fn(async () => ({ fileId: FILE })),
    ...overrides,
  } satisfies EstudioClipClient;
}

const mount = (client: EstudioClipClient, active = true) =>
  render(<ConversationClipCard card={plan} quoteId={QUOTE} active={active} client={client} />);
const createButton = () => screen.getByRole('button', { name: 'Crear' });
const planCard = () => screen.getByRole('region', { name: `Plan del Estudio: ${plan.title}` });
const settle = () => act(async () => { await vi.advanceTimersByTimeAsync(0); });

afterEach(() => { vi.useRealTimers(); vi.restoreAllMocks(); });

it('«Crear» autoriza y confirma con el clic, lo lleva a Drive y lo reproduce en la tarjeta, sin nada al chat', async () => {
  const post = vi.spyOn(api, 'post');
  const client = stub([quoted, withJob('ready')]);
  mount(client);
  expect(planCard()).toHaveTextContent('Como máximo ≈ 0,82 € · lo paga tu proyecto de Google');
  expect(planCard()).not.toHaveTextContent('contesta');
  expect(createButton()).toBeDisabled(); // aún sin leer la cotización
  await waitFor(() => expect(createButton()).toBeEnabled());
  fireEvent.click(createButton());
  const result = await screen.findByRole('region', { name: `Resultado: ${plan.title}` });
  expect(client.authorize).toHaveBeenCalledTimes(1);
  expect(client.authorize).toHaveBeenCalledWith(CLIP_THREAD, QUOTE, expect.any(AbortSignal));
  expect(client.confirm).toHaveBeenCalledWith(CLIP_THREAD, JOB, SHA, expect.any(AbortSignal));
  expect(client.preview).toHaveBeenCalledWith(JOB, expect.any(AbortSignal));
  fireEvent.click(within(result).getByRole('button', { name: 'Reproducir el vídeo aquí' }));
  expect(result.querySelector('iframe')?.getAttribute('src')).toBe(`https://drive.google.com/file/d/${FILE}/preview`);
  expect(post).not.toHaveBeenCalled(); // ya no manda «Sí, crea la pieza.» a la conversación
});

it('un segundo clic mientras se autoriza no lanza otra autorización', async () => {
  let release: (value: { jobId: string; requestSha256: string; status: 'queued' }) => void = () => {};
  const client = stub([quoted, withJob('queued')], {
    authorize: vi.fn(() => new Promise<{ jobId: string; requestSha256: string; status: 'queued' }>(resolve => { release = resolve; })) });
  mount(client);
  await waitFor(() => expect(createButton()).toBeEnabled());
  fireEvent.click(createButton());
  expect(createButton()).toBeDisabled();
  fireEvent.click(createButton());
  await act(async () => release({ jobId: JOB, requestSha256: SHA, status: 'queued' }));
  expect(await screen.findByRole('region', { name: `Creando: ${plan.title}` })).toHaveTextContent('En cola');
  expect(client.authorize).toHaveBeenCalledTimes(1);
  expect(client.confirm).toHaveBeenCalledTimes(1);
});

it('sondea por la cotización hasta que está listo, con el título y la escena del propio turno', async () => {
  vi.useFakeTimers();
  const client = stub([quoted, withJob('queued'), withJob('creating'), withJob('ready')]);
  mount(client);
  await settle();
  fireEvent.click(createButton());
  await settle();
  const creating = screen.getByRole('region', { name: `Creando: ${plan.title}` });
  expect(creating).toHaveTextContent(plan.scenes![0].title);
  expect(creating).toHaveTextContent('En cola');
  expect(creating).not.toHaveTextContent('Vídeo para la ficha');
  await act(async () => { await vi.advanceTimersByTimeAsync(POLL_MS); });
  expect(screen.getByRole('region', { name: `Creando: ${plan.title}` })).toHaveTextContent('Creando');
  await act(async () => { await vi.advanceTimersByTimeAsync(POLL_MS); });
  expect(screen.getByRole('region', { name: `Resultado: ${plan.title}` })).toBeInTheDocument();
  expect(client.quoteJob).toHaveBeenCalledTimes(4);
  expect(client.status).not.toHaveBeenCalled(); // la ruta antigua no distingue google_no_video
});

it('al recargar recupera el estado por la cotización y no ofrece «Crear» si ya hay trabajo', async () => {
  const client = stub([withJob('creating')]);
  mount(client);
  expect(await screen.findByRole('region', { name: `Creando: ${plan.title}` })).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Crear' })).not.toBeInTheDocument();
  expect(client.authorize).not.toHaveBeenCalled();
});

it('lista al recargar: «Guardándose en tu Drive» hasta que la entrega da el fileId', async () => {
  let deliver: (value: { fileId: string }) => void = () => {};
  const client = stub([withJob('ready')], { preview: vi.fn(() => new Promise<{ fileId: string }>(resolve => { deliver = resolve; })) });
  mount(client);
  const pending = await screen.findByRole('status', { name: 'Tu vídeo se creó; se está guardando en tu Drive' });
  expect(pending).toHaveTextContent('Guardándose en tu Drive');
  await act(async () => deliver({ fileId: FILE }));
  expect(screen.getByRole('region', { name: `Resultado: ${plan.title}` })).toBeInTheDocument();
});

it('con la cotización caducada pide el precio de nuevo y no deja crear', async () => {
  const client = stub([{ quoteId: QUOTE, status: 'expired' }]);
  mount(client);
  await screen.findByText(CHAT_CLIP_EXPIRED);
  expect(planCard()).not.toHaveTextContent('Como máximo');
  expect(createButton()).toBeDisabled();
  fireEvent.click(createButton());
  expect(client.authorize).not.toHaveBeenCalled();
  expect(screen.getByRole('button', { name: 'Cambiar' })).toBeEnabled();
});

it('si Google termina sin vídeo lo dice: ni «se creó» ni «Guardado pendiente», y no pide la entrega', async () => {
  const client = stub([withJob('google_no_video')]);
  mount(client);
  const notice = await screen.findByRole('status', { name: `Sin vídeo: ${plan.title}` });
  expect(notice).toHaveTextContent(CHAT_CLIP_NO_VIDEO);
  expect(notice).not.toHaveTextContent('sin coste');
  expect(screen.queryByText('Tu vídeo se creó')).not.toBeInTheDocument();
  expect(screen.queryByText('Guardado pendiente')).not.toBeInTheDocument();
  expect(client.preview).not.toHaveBeenCalled();
});

it('si falla antes de llamar a Google, «No creada · sin coste»', async () => {
  mount(stub([withJob('failed')]));
  expect(await screen.findByRole('status', { name: `No creada · sin coste: ${plan.title}` })).toHaveTextContent(CHAT_CLIP_FAILED);
});

it('generado con la entrega fallida: «Guardado pendiente», y «Comprobar de nuevo» vuelve a leer sin crear nada', async () => {
  const client = stub([withJob('generated_delivery_failed'), withJob('ready')]);
  mount(client);
  const pending = await screen.findByRole('status', { name: 'Tu vídeo se creó; se está guardando en tu Drive' });
  expect(pending).toHaveTextContent('Guardado pendiente');
  fireEvent.click(screen.getByRole('button', { name: 'Comprobar de nuevo' }));
  expect(await screen.findByRole('region', { name: `Resultado: ${plan.title}` })).toBeInTheDocument();
  expect(client.authorize).not.toHaveBeenCalled();
});

it('si falta reconectar Drive para entregarlo, lo dice con el mensaje del servidor', async () => {
  const preview = vi.fn()
    .mockRejectedValueOnce(new ApiError(409, { error: 'drive_not_ready',
      message: 'Reconecta tu Google Drive concediendo guardar archivos para ver tu clip.' }))
    .mockResolvedValueOnce({ fileId: FILE });
  const client = stub([withJob('ready')], { preview });
  mount(client);
  const pending = await screen.findByRole('status', { name: 'Tu vídeo se creó; falta guardarlo en tu Drive' });
  expect(pending).toHaveTextContent('Guardado pendiente');
  expect(pending).toHaveTextContent('Reconecta tu Google Drive concediendo guardar archivos para ver tu clip.');
  expect(pending).not.toHaveTextContent('no tienes que hacer nada');
  fireEvent.click(screen.getByRole('button', { name: 'Comprobar de nuevo' }));
  expect(await screen.findByRole('region', { name: `Resultado: ${plan.title}` })).toBeInTheDocument();
});

it('si el clic falla y la lectura confirma que no hay nada en marcha, dice que no se ha cobrado y vuelve a «Para crear»', async () => {
  const client = stub([quoted], { authorize: vi.fn(async () => {
    throw new ApiError(400, { error: 'not_authorizable', message: 'No se pudo autorizar esta cotización.' }); }) });
  mount(client);
  await waitFor(() => expect(createButton()).toBeEnabled());
  fireEvent.click(createButton());
  expect(await screen.findByRole('alert')).toHaveTextContent(CHAT_CLIP_NOT_CHARGED);
  expect(client.confirm).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button', { name: 'Reintentar' }));
  await waitFor(() => expect(createButton()).toBeEnabled());
  expect(client.authorize).toHaveBeenCalledTimes(1); // volver a comprobar no autoriza: solo «Crear»
});

it('si la confirmación falla pero el trabajo ya está en marcha, enseña su estado y no promete «sin coste»', async () => {
  const client = stub([quoted, withJob('creating')], { confirm: vi.fn(async () => {
    throw new ApiError(400, { error: 'not_confirmable', message: 'No se pudo confirmar esta generación.' }); }) });
  mount(client);
  await waitFor(() => expect(createButton()).toBeEnabled());
  fireEvent.click(createButton());
  expect(await screen.findByRole('region', { name: `Creando: ${plan.title}` })).toBeInTheDocument();
  expect(screen.queryByText(/cobrado/)).not.toBeInTheDocument();
});

it('si el clic falla y no se puede leer el estado, no promete nada y deja volver a comprobar', async () => {
  const offline = new TypeError('Failed to fetch');
  const client = stub([quoted, offline], { authorize: vi.fn(async () => { throw offline; }) });
  mount(client);
  await waitFor(() => expect(createButton()).toBeEnabled());
  fireEvent.click(createButton());
  const alert = await screen.findByRole('alert');
  expect(alert).toHaveTextContent(CHAT_CLIP_UNKNOWN);
  expect(alert).not.toHaveTextContent('cobrado');
  expect(screen.getByRole('button', { name: 'Comprobar de nuevo' })).toBeInTheDocument();
});

it('confirmado pero sin poder leer el estado después: no promete nada y deja volver a comprobar', async () => {
  const client = stub([quoted, new TypeError('Failed to fetch'), withJob('creating')]);
  mount(client);
  await waitFor(() => expect(createButton()).toBeEnabled());
  fireEvent.click(createButton());
  const alert = await screen.findByRole('alert');
  expect(alert).toHaveTextContent(CHAT_CLIP_UNKNOWN);
  expect(alert).toHaveTextContent('Creando'); // ya hay trabajo: deja de ser «Para crear»
  expect(alert).not.toHaveTextContent('cobrado');
  fireEvent.click(screen.getByRole('button', { name: 'Comprobar de nuevo' }));
  expect(await screen.findByRole('region', { name: `Creando: ${plan.title}` })).toBeInTheDocument();
  expect(client.authorize).toHaveBeenCalledTimes(1);
});

it('si tarda más de lo normal deja de sondear, lo dice y «Comprobar de nuevo» lo retoma', async () => {
  vi.useFakeTimers();
  const client = stub([withJob('creating')]);
  mount(client);
  await settle();
  await act(async () => { await vi.advanceTimersByTimeAsync(POLL_MS * MAX_POLLS); });
  expect(client.quoteJob).toHaveBeenCalledTimes(MAX_POLLS);
  expect(screen.getByRole('alert')).toHaveTextContent(CHAT_CLIP_SLOW);
  await act(async () => { await vi.advanceTimersByTimeAsync(POLL_MS * 4); });
  expect(client.quoteJob).toHaveBeenCalledTimes(MAX_POLLS); // ya no sondea solo
  fireEvent.click(screen.getByRole('button', { name: 'Comprobar de nuevo' }));
  await settle();
  expect(screen.getByRole('region', { name: `Creando: ${plan.title}` })).toBeInTheDocument();
});

it('autorizada sin confirmar: «Crear» repite authorize y confirma; si no prende, no vuelve a ofrecer «Crear»', async () => {
  const client = stub([withJob('unconfirmed')]);
  mount(client);
  await waitFor(() => expect(createButton()).toBeEnabled());
  fireEvent.click(createButton());
  const stuck = await screen.findByRole('status', { name: `Sin confirmar · sin coste: ${plan.title}` });
  expect(stuck).toHaveTextContent(CHAT_CLIP_STUCK);
  expect(screen.queryByRole('button', { name: 'Crear' })).not.toBeInTheDocument();
  expect(client.authorize).toHaveBeenCalledTimes(1);
  expect(client.confirm).toHaveBeenCalledWith(CLIP_THREAD, JOB, SHA, expect.any(AbortSignal));
});

it('fuera del último mensaje no hay «Crear», pero el estado se lee y el vídeo se ve', async () => {
  const idle = mount(stub([quoted]), false);
  await waitFor(() => expect(planCard()).toBeInTheDocument());
  expect(screen.queryByRole('button', { name: 'Crear' })).not.toBeInTheDocument();
  idle.unmount();
  mount(stub([withJob('ready')]), false);
  const result = await screen.findByRole('region', { name: `Resultado: ${plan.title}` });
  expect(within(result).getByRole('button', { name: 'Reproducir el vídeo aquí' })).toBeEnabled();
});

it('sin acceso al Estudio lo dice con el mensaje del servidor y no ofrece «Crear»', async () => {
  mount(stub([new ApiError(403, { error: 'pilot_only', message: 'El Estudio no está disponible para tu cuenta.' })]));
  expect(await screen.findByRole('alert')).toHaveTextContent('El Estudio no está disponible para tu cuenta.');
  expect(screen.queryByRole('button', { name: 'Crear' })).not.toBeInTheDocument();
});
