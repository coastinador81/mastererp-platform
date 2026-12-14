import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { api, ApiError } from '@/shared/api/client';
import { clipQuoteJob, type ClipQuoteJob, type EstudioClipClient } from '../api/estudioClip';
import { CHAT_CLIP_DRIVE_NOTE, CHAT_CLIP_EXPIRED, CHAT_CLIP_FAILED, CHAT_CLIP_NO_VIDEO, CHAT_CLIP_STUCK,
  ConversationClipCard } from '../components/ConversationClipCard';
import { ConversationEstudioCard } from '../components/ConversationEstudioCard';
import { CHAT_CLIP_NOT_CHARGED, CHAT_CLIP_SLOW, CHAT_CLIP_UNKNOWN } from '../hooks/chatClip';
import { MAX_POLLS, POLL_MS } from '../hooks/estudioClip';
import { chatClipResultCard } from '../model/chatClip';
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

// `active`: la tarjeta de vídeo más reciente del hilo; `last`: está en el último mensaje (por defecto, si es la activa).
const mount = (client: EstudioClipClient, active = true, last = active) =>
  render(<ConversationClipCard card={plan} quoteId={QUOTE} active={active} last={last} client={client} />);
const createButton = () => screen.getByRole('button', { name: 'Crear' });
const openViewer = (result: HTMLElement) => {
  fireEvent.click(within(result).getByRole('button', { name: 'Ver en grande (vista ampliada)' }));
  return screen.getByRole('dialog', { name: plan.title });
};
const noCreate = () => expect(screen.queryByRole('button', { name: 'Crear' })).not.toBeInTheDocument();
const planCard = () => screen.getByRole('region', { name: `Plan del Estudio: ${plan.title}` });
const settle = () => act(async () => { await vi.advanceTimersByTimeAsync(0); });
const refused = (code: string) => vi.fn(async () => { throw new ApiError(400, { error: code, message: 'No se pudo.' }); });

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
  const pending = await screen.findByRole('status', { name: 'Tu pieza se creó; se está guardando en tu Google Cloud' });
  expect(pending).toHaveTextContent('Guardándose en tu Google Cloud');
  await act(async () => deliver({ fileId: FILE }));
  expect(screen.getByRole('region', { name: `Resultado: ${plan.title}` })).toBeInTheDocument();
});

it('con la cotización caducada pide el precio de nuevo, sin un «Crear» que no hace nada', async () => {
  const client = stub([{ quoteId: QUOTE, status: 'expired' }]);
  mount(client);
  await screen.findByText(CHAT_CLIP_EXPIRED);
  expect(planCard()).not.toHaveTextContent('Como máximo');
  noCreate();
  expect(screen.getByRole('button', { name: 'Cambiar' })).toBeEnabled(); // lleva al chat para pedir el precio
  expect(client.authorize).not.toHaveBeenCalled();
});

// Decisión del dueño (02-12-2026, condición P2 de REA): si el precio o la confirmación caducan, «Crear» no la renueva y
// la tarjeta lo dice; ningún camino deja un «Crear» que no hace nada.
it.each<[string, ClipQuoteJob, Partial<EstudioClipClient>, string]>([
  ['la cotización caducó (authorize da 400)', { quoteId: QUOTE, status: 'expired' }, { authorize: refused('not_authorizable') }, CHAT_CLIP_EXPIRED],
  ['la confirmación caducó sin despacho', withJob('failed'), {}, CHAT_CLIP_FAILED],
  ['la confirmación no prendió', withJob('unconfirmed'), {}, CHAT_CLIP_STUCK],
])('tras un «Crear» en la sesión, si %s, lo dice y no queda ningún «Crear»', async (_case, read, overrides, text) => {
  const client = stub([quoted, read], overrides);
  mount(client);
  await waitFor(() => expect(createButton()).toBeEnabled());
  fireEvent.click(createButton());
  expect(await screen.findByText(text)).toBeInTheDocument();
  noCreate();
  expect(screen.queryByText(/Vuelve a intentarlo/)).not.toBeInTheDocument();
  expect(client.authorize).toHaveBeenCalledTimes(1);
});

it('si Google termina sin vídeo lo dice: ni «se creó» ni «Guardado pendiente», y no pide la entrega', async () => {
  const client = stub([withJob('google_no_video')]);
  mount(client);
  const notice = await screen.findByRole('status', { name: `Sin vídeo: ${plan.title}` });
  expect(notice).toHaveTextContent(CHAT_CLIP_NO_VIDEO);
  expect(notice).not.toHaveTextContent('sin coste');
  expect(screen.queryByText('Tu pieza se creó')).not.toBeInTheDocument();
  expect(screen.queryByText('Guardado pendiente')).not.toBeInTheDocument();
  expect(client.preview).not.toHaveBeenCalled();
});

it('si falla antes de llamar a Google o su confirmación caducó sin despacho, «No creada · sin coste» y sin «Crear»', async () => {
  mount(stub([withJob('failed')]));
  expect(await screen.findByRole('status', { name: `No creada · sin coste: ${plan.title}` })).toHaveTextContent(CHAT_CLIP_FAILED);
  noCreate();
});

it('generado con la entrega fallida: «No se pudo guardar», sin prometer que se guarda, y «Comprobar de nuevo» vuelve a leer sin crear nada', async () => {
  const client = stub([withJob('generated_delivery_failed'), withJob('ready')]);
  mount(client);
  const pending = await screen.findByRole('status', { name: 'Tu pieza se creó; falta guardarla en tu Google Cloud' });
  expect(pending).toHaveTextContent('No se pudo guardar');
  expect(pending).not.toHaveTextContent('no tienes que hacer nada');
  expect(pending).not.toHaveTextContent('sin coste');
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
  const pending = await screen.findByRole('status', { name: 'Tu pieza se creó; falta guardarla en tu Google Cloud' });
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

it('una tarjeta de vídeo que no es la activa no tiene «Crear», pero el estado se lee y el vídeo se ve', async () => {
  const idle = mount(stub([quoted]), false);
  await waitFor(() => expect(planCard()).toBeInTheDocument());
  noCreate();
  idle.unmount();
  mount(stub([withJob('ready')]), false);
  const result = await screen.findByRole('region', { name: `Resultado: ${plan.title}` });
  expect(within(result).getByRole('button', { name: 'Reproducir el vídeo aquí' })).toBeEnabled();
  expect(within(result).getByText(CHAT_CLIP_DRIVE_NOTE)).toBeInTheDocument();
  expect(within(result).queryByRole('button', { name: 'Descargar' })).not.toBeInTheDocument();
  // Su vista ampliada tampoco ofrece «Publicar».
  expect(within(openViewer(result)).queryByRole('button', { name: 'Publicar' })).not.toBeInTheDocument();
});

it('el vídeo terminado del chat no ofrece «Publicar», ni en su vista ampliada, y avisa de que Drive puede tardar', async () => {
  mount(stub([withJob('ready')]));
  const result = await screen.findByRole('region', { name: `Resultado: ${plan.title}` });
  expect(CHAT_CLIP_DRIVE_NOTE).toBe('Drive puede tardar unos minutos en dejar el vídeo listo para verse.');
  expect(within(result).getByText(CHAT_CLIP_DRIVE_NOTE)).toHaveClass('estudio-foot');
  expect(within(result).queryByRole('button', { name: 'Publicar' })).not.toBeInTheDocument();
  expect(within(result).getByRole('button', { name: 'Descargar' })).toBeEnabled();
  expect(within(result).getByRole('button', { name: 'Cambiar una escena' })).toBeEnabled();
  // Decisión 4 del dueño (02-12-2026) también en el visor ⤢: sin «Publicar», que mandaba «Sí, publícalo.» al chat.
  const viewer = openViewer(result);
  expect(within(viewer).queryByRole('button', { name: 'Publicar' })).not.toBeInTheDocument();
  expect(within(viewer).getByRole('button', { name: 'Descargar' })).toBeEnabled();
  expect(within(viewer).getByRole('button', { name: 'Cambiar una escena' })).toBeEnabled();
  expect(viewer.querySelector('iframe')?.getAttribute('src')).toBe(`https://drive.google.com/file/d/${FILE}/preview`);
});

it('fuera del vídeo del chat, la tarjeta de resultado, su vista ampliada y la de «Para publicar» siguen igual', () => {
  const view = render(<ConversationEstudioCard card={chatClipResultCard(plan, FILE)} active />);
  const result = screen.getByRole('region', { name: `Resultado: ${plan.title}` });
  expect(within(result).getByRole('button', { name: 'Publicar' })).toBeEnabled();
  expect(result).not.toHaveTextContent(CHAT_CLIP_DRIVE_NOTE);
  expect(within(openViewer(result)).getByRole('button', { name: 'Publicar' })).toBeEnabled();
  view.unmount();
  render(<ConversationEstudioCard active card={{ kind: 'publish', threadId: CLIP_THREAD, title: 'Ficha de la taza',
    publishTarget: { label: 'Amazon', detail: 'Imagen principal de la ficha' } }} />);
  const publish = screen.getByRole('region', { name: 'Para publicar: Ficha de la taza' });
  expect(within(publish).getByRole('button', { name: 'Publicar' })).toBeEnabled();
  expect(publish).toHaveTextContent('o contesta «sí»');
});

it('fuera del último mensaje, «Comprobar de nuevo» va como botón secundario, también en la tarjeta de vídeo más reciente', async () => {
  for (const [read, active, last, style] of [
    [withJob('generated_delivery_failed'), false, false, 'estudio-secondary'],
    [withJob('generated_delivery_failed'), true, false, 'estudio-secondary'],
    [withJob('generated_delivery_failed'), true, true, 'estudio-primary'],
    [withJob('ready'), false, false, 'estudio-secondary'], [withJob('ready'), true, false, 'estudio-secondary'],
    [new TypeError('Failed to fetch'), false, false, 'estudio-secondary'],
    [new TypeError('Failed to fetch'), true, false, 'estudio-secondary'],
    [new TypeError('Failed to fetch'), true, true, 'estudio-primary'],
  ] as Array<[ClipQuoteJob | Error, boolean, boolean, string]>) {
    const view = mount(stub([read], { preview: vi.fn(async () => { throw new ApiError(409, { error: 'storage_pending' }); }) }), active, last);
    expect(await screen.findByRole('button', { name: 'Comprobar de nuevo' })).toHaveClass(style);
    view.unmount();
  }
});

// Decisión del dueño (02-12-2026): lo que se queda aunque el cliente escriba después es «Crear», mientras el precio
// valga; el resto de acciones de la tarjeta de vídeo, como en las demás tarjetas del Estudio, solo en el último mensaje.
it('la tarjeta de vídeo más reciente fuera del último mensaje conserva «Crear», pero no las demás acciones', async () => {
  const quotedView = mount(stub([quoted]), true, false);
  await waitFor(() => expect(createButton()).toBeEnabled());
  expect(screen.getByRole('button', { name: 'Cambiar' })).toBeEnabled();
  quotedView.unmount();
  const expired = mount(stub([{ quoteId: QUOTE, status: 'expired' }]), true, false);
  await screen.findByText(CHAT_CLIP_EXPIRED);
  expect(screen.getByRole('button', { name: 'Cambiar' })).toBeEnabled(); // lleva al chat para pedir el precio
  expired.unmount();
  const ready = mount(stub([withJob('ready')]), true, false);
  const result = await screen.findByRole('region', { name: `Resultado: ${plan.title}` });
  expect(within(result).getByRole('button', { name: 'Reproducir el vídeo aquí' })).toBeEnabled();
  expect(within(result).getByText(CHAT_CLIP_DRIVE_NOTE)).toBeInTheDocument();
  expect(within(result).queryByRole('button', { name: 'Descargar' })).not.toBeInTheDocument();
  expect(within(result).queryByRole('button', { name: 'Cambiar una escena' })).not.toBeInTheDocument();
  ready.unmount();
  for (const [read, eyebrow] of [[withJob('google_no_video'), 'Sin vídeo'], [withJob('failed'), 'No creada · sin coste']] as const) {
    const view = mount(stub([read]), true, false);
    expect(await screen.findByRole('status', { name: `${eyebrow}: ${plan.title}` })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Cambiar' })).not.toBeInTheDocument();
    view.unmount();
  }
});

it('«Reintentar» sigue la regla de «Crear»: sólido en la más reciente aunque el cliente escriba, y en una anterior no sale', async () => {
  const client = stub([quoted], { authorize: refused('not_authorizable') });
  const view = mount(client);
  await waitFor(() => expect(createButton()).toBeEnabled());
  fireEvent.click(createButton());
  expect(await screen.findByRole('button', { name: 'Reintentar' })).toHaveClass('estudio-primary');
  view.rerender(<ConversationClipCard card={plan} quoteId={QUOTE} active last={false} client={client} />);
  expect(screen.getByRole('button', { name: 'Reintentar' })).toHaveClass('estudio-primary');
  // Llega otra tarjeta de vídeo: esta ya no puede crear. Conserva su precio, sin «Reintentar» ni «Crear».
  view.rerender(<ConversationClipCard card={plan} quoteId={QUOTE} active={false} last={false} client={client} />);
  expect(planCard()).toHaveTextContent('Como máximo ≈ 0,82 €');
  expect(within(planCard()).queryAllByRole('button')).toEqual([]);
  expect(screen.queryByRole('button', { name: 'Reintentar' })).not.toBeInTheDocument();
  expect(screen.queryByText(/Vuelve a intentarlo/)).not.toBeInTheDocument();
  expect(client.quoteJob).toHaveBeenCalledTimes(2); // cambiar de activa no vuelve a leer ni autoriza nada
  expect(client.authorize).toHaveBeenCalledTimes(1);
});

it('un estado que la web no conoce, con el trabajo ya en marcha en la sesión: «Creando» y «Comprobar de nuevo», sin «Crear»', async () => {
  // La lectura real (clipQuoteJob) falla cerrada ante un estado que no está en el contrato.
  vi.spyOn(api, 'get').mockResolvedValueOnce(quoted).mockResolvedValue({ quoteId: QUOTE, status: 'confirmation_expired', jobId: JOB });
  const client = stub([], { quoteJob: clipQuoteJob });
  mount(client);
  await waitFor(() => expect(createButton()).toBeEnabled());
  fireEvent.click(createButton());
  const alert = await screen.findByRole('alert');
  expect(alert).toHaveTextContent('Creando');
  expect(alert).toHaveTextContent(CHAT_CLIP_UNKNOWN);
  expect(alert).not.toHaveTextContent('cobrado');
  expect(within(alert).getByRole('button', { name: 'Comprobar de nuevo' })).toBeEnabled();
  noCreate();
  expect(client.confirm).toHaveBeenCalledTimes(1);
});

it('sin acceso al Estudio lo dice con el mensaje del servidor y no ofrece «Crear»', async () => {
  mount(stub([new ApiError(403, { error: 'pilot_only', message: 'El Estudio no está disponible para tu cuenta.' })]));
  expect(await screen.findByRole('alert')).toHaveTextContent('El Estudio no está disponible para tu cuenta.');
  expect(screen.queryByRole('button', { name: 'Crear' })).not.toBeInTheDocument();
});

it('la voz en off y la música se presentan como audio de Google, nunca con el modelo', () => {
  const voice: EstudioCard = { ...plan, title: 'Voz del anuncio',
    meta: { format: 'Voz en off', scenes: 1, engineLabel: 'Chirp 3 HD' } };
  const music: EstudioCard = { ...plan, title: 'Música del anuncio',
    meta: { format: 'Música', scenes: 1, durationSec: 30, engineLabel: 'Lyria 3' } };
  const view = render(<ConversationEstudioCard card={voice} active />);
  expect(screen.getByText(/Voz en off · 1 escena · Audio con IA de Google/)).toBeInTheDocument();
  view.unmount();
  render(<ConversationEstudioCard card={music} active />);
  expect(screen.getByText(/Música · 1 escena · 30 s · Audio con IA de Google/)).toBeInTheDocument();
  expect(screen.queryByText(/Lyria|Chirp/)).not.toBeInTheDocument();
});
