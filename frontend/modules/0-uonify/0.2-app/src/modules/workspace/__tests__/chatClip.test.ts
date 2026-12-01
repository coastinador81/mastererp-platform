import { api, ApiError } from '@/shared/api/client';
import { clipQuoteJob, estudioClipThreadId, type ClipQuoteJobState } from '../api/estudioClip';
import { chatClipCreatingCard, chatClipPhase, chatClipPolls, chatClipQuoteId, chatClipResultCard } from '../model/chatClip';
import { estudioCardOf, type EstudioCard } from '../model/estudioCard';

// Tarjeta «Para crear» del vídeo desde texto tal como la manda el servidor (contrato del paso 5): sin items, version
// ni progress. Red interna: la prueba del dueño es por la interfaz real (dev.uonify.com).
const QUOTE = '3f1d2c4b-5a6e-4f70-8a9b-0c1d2e3f4a5b';
const JOB = '9a8b7c6d-5e4f-4a3b-8c2d-1e0f9a8b7c6d';
const CLIP_THREAD = estudioClipThreadId('thread-1733000000000-ab12');
const SERVER_CARD = { kind: 'plan', threadId: CLIP_THREAD, title: 'Taza humeante al amanecer',
  meta: { format: 'Vídeo rápido', scenes: 1, durationSec: 8, aspect: '16:9', resolution: '720p', engineLabel: 'Vídeo con IA de Google' },
  scenes: [{ index: 1, title: 'Una taza de café humea junto a la ventana mientras sale el sol.' }],
  maxEur: '0.82', payer: 'customer_google_project', quoteId: QUOTE };
const plan = estudioCardOf(SERVER_CARD, 'assistant') as EstudioCard;

afterEach(() => vi.restoreAllMocks());

it('la tarjeta del servidor pasa la guarda y solo se cablea la de este hilo, con cotización y precio', () => {
  expect(plan).toEqual(SERVER_CARD);
  expect(CLIP_THREAD).toBe('estudio-clip:thread-1733000000000-ab12');
  expect(chatClipQuoteId(plan, CLIP_THREAD)).toBe(QUOTE);
  expect(chatClipQuoteId(plan, estudioClipThreadId('otro-hilo'))).toBeNull();
  // Sin precio no hay cotización: se pinta tal cual, sin «Crear» ni llamadas.
  expect(chatClipQuoteId({ ...plan, maxEur: null, quoteId: null }, CLIP_THREAD)).toBeNull();
  expect(chatClipQuoteId({ ...plan, quoteId: null }, CLIP_THREAD)).toBeNull();
  expect(chatClipQuoteId({ ...plan, maxEur: null }, CLIP_THREAD)).toBeNull();
  expect(chatClipQuoteId({ ...plan, quoteId: QUOTE.toUpperCase() }, CLIP_THREAD)).toBeNull();
  expect(chatClipQuoteId({ ...plan, quoteId: 'cotizacion' }, CLIP_THREAD)).toBeNull();
  expect(chatClipQuoteId({ ...plan, kind: 'creating' }, CLIP_THREAD)).toBeNull();
});

it.each<[ClipQuoteJobState, boolean, string]>([
  ['quoted', false, 'plan'], ['quoted', true, 'plan'],
  ['unconfirmed', false, 'plan'], ['unconfirmed', true, 'stuck'],
  ['expired', false, 'expired'],
  ['queued', false, 'creating'], ['creating', true, 'creating'], ['generated_delivery_pending', true, 'creating'],
  ['ready', true, 'delivering'], ['generated_delivery_failed', false, 'deliveryFailed'],
  ['google_no_video', true, 'noVideo'], ['failed', true, 'failed'],
])('%s (confirmado en esta sesión: %s) → %s', (state, confirmed, phase) => {
  expect(chatClipPhase(state, confirmed)).toBe(phase);
});

it('solo se sondea mientras el trabajo está en cola, generándose o entregándose al almacén', () => {
  const polled = (['quoted', 'expired', 'unconfirmed', 'queued', 'creating', 'generated_delivery_pending',
    'generated_delivery_failed', 'google_no_video', 'ready', 'failed'] as ClipQuoteJobState[]).filter(chatClipPolls);
  expect(polled).toEqual(['queued', 'creating', 'generated_delivery_pending']);
});

it('las tarjetas «Creando» y de resultado llevan el título y la escena del propio turno', () => {
  const creating = chatClipCreatingCard(plan, 'creandose');
  expect(creating).toEqual({ kind: 'creating', threadId: CLIP_THREAD, title: 'Taza humeante al amanecer', meta: plan.meta,
    items: [{ index: 1, title: plan.scenes![0].title, state: 'creandose', durationSec: 8 }], progress: { current: 1, total: 1 } });
  const result = chatClipResultCard(plan, 'drive-file-0123456789');
  expect(result).toMatchObject({ kind: 'result', title: 'Taza humeante al amanecer', version: 1, previewFileId: 'drive-file-0123456789',
    items: [{ index: 1, title: plan.scenes![0].title, state: 'lista', durationSec: 8 }] });
  // Pasan la misma guarda card-safe que cualquier tarjeta del Estudio.
  expect(estudioCardOf(creating, 'assistant')).toBeDefined();
  expect(estudioCardOf(result, 'assistant')).toBeDefined();
  expect(JSON.stringify([creating, result])).not.toMatch(/Vídeo para la ficha|Clip para la ficha/);
});

it('lee el estado por la cotización en el hilo dedicado, sin efectos ni Origin', async () => {
  const get = vi.spyOn(api, 'get').mockResolvedValue({ quoteId: QUOTE, status: 'quoted' });
  const post = vi.spyOn(api, 'post');
  const signal = new AbortController().signal;
  expect(await clipQuoteJob(CLIP_THREAD, QUOTE, signal)).toEqual({ quoteId: QUOTE, status: 'quoted' });
  expect(get).toHaveBeenCalledWith(
    `/uony/threads/estudio-clip%3Athread-1733000000000-ab12/creative-clips/quotes/${QUOTE}/job`, { signal });
  get.mockResolvedValueOnce({ quoteId: QUOTE, status: 'google_no_video', jobId: JOB });
  expect(await clipQuoteJob(CLIP_THREAD, QUOTE)).toEqual({ quoteId: QUOTE, status: 'google_no_video', jobId: JOB });
  expect(post).not.toHaveBeenCalled();
});

it.each([
  null,
  { quoteId: JOB, status: 'quoted' },
  { quoteId: QUOTE, status: 'pending' },
  { quoteId: QUOTE, status: 'creating' },
  { quoteId: QUOTE, status: 'ready', jobId: '' },
  { quoteId: QUOTE, status: 'quoted', jobId: JOB },
  { quoteId: QUOTE, status: 'expired', jobId: JOB },
])('falla cerrado ante una respuesta inesperada: %j', async response => {
  vi.spyOn(api, 'get').mockResolvedValue(response);
  await expect(clipQuoteJob(CLIP_THREAD, QUOTE)).rejects.toBeInstanceOf(ApiError);
});
