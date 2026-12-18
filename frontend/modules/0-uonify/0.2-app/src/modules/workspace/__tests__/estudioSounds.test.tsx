import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { api } from '@/shared/api/client';
import { estudioSoundOf } from '../api/estudioSounds';
import { EstudioSoundDialog } from '../components/views/EstudioSoundDialog';

afterEach(() => vi.restoreAllMocks());

const mount = (node: React.ReactNode) => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>{node}</QueryClientProvider>);

describe('Voces y Músicas de Estudio', () => {
  it('lee solo sonidos con la forma del contrato', () => {
    expect(estudioSoundOf({ id: 's1', kind: 'voice', name: 'Voz Dani', source: 'clone', voiceId: 'v1', characters: ['Ana'] }))
      .toMatchObject({ kind: 'voice', voiceId: 'v1', characters: ['Ana'] });
    expect(estudioSoundOf({ id: 's1', kind: 'video', name: 'X', source: 'clone' })).toBeNull();
    expect(estudioSoundOf({ id: 's1', kind: 'voice', name: '', source: 'library' })).toBeNull();
  });

  it('clonar exige audio y la casilla de derechos antes de enviar nada', async () => {
    vi.spyOn(api, 'get').mockResolvedValue({ voices: [] });
    const post = vi.spyOn(api, 'post').mockResolvedValue({ sound: { id: 's9', kind: 'voice', name: 'Mi voz', source: 'clone', voiceId: 'v9' } });
    const created = vi.fn();
    mount(<EstudioSoundDialog kind="voice" musicPieces={[]} onClose={() => undefined} onCreated={created} />);
    fireEvent.click(screen.getByRole('button', { name: /Clonar una voz/ }));
    fireEvent.change(screen.getByLabelText('Nombre'), { target: { value: '@Mi voz' } });
    expect(screen.getByText('En el chat: @Mivoz', { exact: false })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Guardar voz' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Sube al menos un audio');
    const file = new File(['ID3audio'], 'voz.mp3', { type: 'audio/mpeg' });
    fireEvent.change(document.querySelector('input[type=file]')!, { target: { files: [file] } });
    fireEvent.click(screen.getByRole('button', { name: 'Guardar voz' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('derechos');
    expect(post).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('checkbox'));
    fireEvent.click(screen.getByRole('button', { name: 'Guardar voz' }));
    await waitFor(() => expect(created).toHaveBeenCalled());
    const body = post.mock.calls[0][1] as FormData;
    expect(post.mock.calls[0][0]).toBe('/uony/estudio/sounds/voices/clone');
    expect(body.get('rights')).toBe('true');
    expect(body.get('name')).toBe('Mi voz');
  });

  it('música: elige una de las músicas ya creadas', async () => {
    const post = vi.spyOn(api, 'post').mockResolvedValue({ sound: { id: 'm1', kind: 'music', name: 'Fondo', source: 'piece', quoteId: 'q1' } });
    const created = vi.fn();
    mount(<EstudioSoundDialog kind="music" musicPieces={[{ quoteId: 'q1', title: 'Fondo' }]} onClose={() => undefined} onCreated={created} />);
    fireEvent.click(screen.getByRole('button', { name: 'Fondo' }));
    fireEvent.click(screen.getByRole('button', { name: 'Guardar música' }));
    await waitFor(() => expect(created).toHaveBeenCalled());
    expect(post).toHaveBeenCalledWith('/uony/estudio/sounds/music', { name: 'Fondo', quoteId: 'q1' });
  });
});
