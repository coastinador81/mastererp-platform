import { useRef } from 'react';
import { act, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { api } from '@/shared/api/client';
import { GoogleAiPicker } from '../components/composer/GoogleAiPicker';
import { useGooglePreferences, type GoogleOptions } from '../hooks/googlePreferences';
import { useComposerStore } from '../hooks/composerStore';
import { setUi } from '../hooks/uiStore';

vi.mock('@/shared/api/config', () => ({ USE_MOCKS: false, API_BASE: '/api' }));
vi.mock('@/modules/auth', () => ({
  currentAccountEmail: () => 'dueno@example.test', openSignIn: vi.fn(),
  useSession: () => ({ status: 'ready', user: { email: 'dueno@example.test' } }),
}));
const data: GoogleOptions = {
  models: [{ id: 'gemini-3.5-flash', label: 'Calidad media', short: 'Media', detail: '', efforts: ['low', 'medium'] },
    { id: 'gemini-3.1-pro-preview', label: 'Calidad alta', short: 'Alta', detail: '', efforts: ['low', 'medium'] }],
  efforts: [{ id: 'low', label: 'Bajo' }, { id: 'medium', label: 'Medio' }],
  preferences: { model: 'gemini-3.1-pro-preview', effort: 'medium' }, autoPolicy: '' };
function Picker() { const form = useRef<HTMLFormElement>(null); return <form ref={form}><GoogleAiPicker form={form} /></form>; }
beforeEach(() => {
  useGooglePreferences.setState({ account: null, data: null, saving: false });
  useComposerStore.setState({ draft: '', picker: null, status: '' }); setUi({ pendingReply: null });
});
afterEach(() => vi.restoreAllMocks());

it('Auto guardado no vuelve a «Alta» al montarse otro selector con la caché antigua (prueba en ai-dev, 11-12)', async () => {
  vi.spyOn(api, 'get').mockResolvedValue(data);
  vi.spyOn(api, 'put').mockImplementation(async (_url, body) => body as never);
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: 30_000 } } });
  const first = render(<QueryClientProvider client={client}><Picker /></QueryClientProvider>);
  await userEvent.click(await screen.findByRole('button', { name: /^Modelo: Calidad alta/ }));
  await userEvent.click(screen.getByRole('menuitemradio', { name: /Auto \(Uony\)/ }));
  await waitFor(() => expect(screen.getByRole('button', { name: /^Modelo: Auto/ })).toBeInTheDocument());
  first.unmount();
  render(<QueryClientProvider client={client}><Picker /></QueryClientProvider>);
  await waitFor(() => expect(screen.getByRole('button', { name: /^Modelo: Auto/ })).toBeInTheDocument());
  expect(screen.queryByRole('button', { name: /^Modelo: Calidad alta/ })).not.toBeInTheDocument();
});

it('al acabar una respuesta relee la IA guardada, por si Uony la cambió desde el chat', async () => {
  const get = vi.spyOn(api, 'get').mockResolvedValueOnce(data)
    .mockResolvedValueOnce({ ...data, preferences: { model: 'auto', effort: 'medium' } });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: 30_000 } } });
  render(<QueryClientProvider client={client}><Picker /></QueryClientProvider>);
  await screen.findByRole('button', { name: /^Modelo: Calidad alta/ });
  act(() => setUi({ pendingReply: { threadId: 't', requestId: 'r' } as never }));
  act(() => setUi({ pendingReply: null }));
  await waitFor(() => expect(screen.getByRole('button', { name: /^Modelo: Auto/ })).toBeInTheDocument());
  expect(get).toHaveBeenCalledTimes(2);
});

it('el selector se abre mientras Uony responde (11-12, el dueño no podía desplegarlo)', async () => {
  vi.spyOn(api, 'get').mockResolvedValue(data);
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: 30_000 } } });
  render(<QueryClientProvider client={client}><Picker /></QueryClientProvider>);
  await screen.findByRole('button', { name: /^Modelo: Calidad alta/ });
  act(() => setUi({ pendingReply: { threadId: 't', requestId: 'r' } as never }));
  const trigger = screen.getByRole('button', { name: /^Modelo: Calidad alta/ });
  expect(trigger).toBeEnabled();
  await userEvent.click(trigger);
  expect(screen.getByRole('menuitemradio', { name: /Auto \(Uony\)/ })).toBeInTheDocument();
});
