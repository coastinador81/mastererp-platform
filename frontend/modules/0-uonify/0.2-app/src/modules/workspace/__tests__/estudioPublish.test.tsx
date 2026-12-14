import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { describe, expect, it, vi } from 'vitest';
import { socialApi } from '@/modules/social';
import { EstudioPublishButton, estudioJobIdOf } from '../components/views/EstudioPublish';

function mount() {
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter>
    <EstudioPublishButton jobId="job-1" title="Reloj" />
  </MemoryRouter></QueryClientProvider>);
}

describe('Publicar desde Estudio', () => {
  it('saca el trabajo de la URL de medios de la pieza', () => {
    expect(estudioJobIdOf('/api/uony/estudio/clips/job-1/media')).toBe('job-1');
    expect(estudioJobIdOf('/api/uony/estudio/clips/job-1/media?download=1')).toBe('job-1');
    expect(estudioJobIdOf(undefined)).toBeNull();
  });

  it('publica solo al pulsar, en la red conectada, y sigue la publicación hasta el enlace', async () => {
    vi.spyOn(socialApi, 'networks').mockResolvedValue({ networks: [
      { id: 'tiktok', name: 'TikTok', status: 'connected', account: '@marca', privateOnly: true },
      { id: 'youtube', name: 'YouTube', status: 'app_pending' },
      { id: 'x', name: 'X', status: 'disconnected' },
    ] });
    const publish = vi.spyOn(socialApi, 'publish').mockResolvedValue({ publication: { id: 'p1', network: 'tiktok', status: 'queued' } });
    vi.spyOn(socialApi, 'publication').mockResolvedValue({ publication: { id: 'p1', network: 'tiktok', status: 'published', url: 'https://www.tiktok.com/@marca/video/1' } });
    mount();
    fireEvent.click(screen.getByRole('button', { name: 'Publicar' }));
    const button = await screen.findByRole('button', { name: 'Publicar en TikTok' });
    expect(screen.getByText(/YouTube está revisando la app de Uonify/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Conectar en Nexus' })).toHaveAttribute('href', '/espacio/nexus');
    expect(screen.getByText(/Se publicará en privado/)).toBeInTheDocument();
    expect(publish).not.toHaveBeenCalled();
    fireEvent.change(screen.getByRole('textbox'), { target: { value: 'Nuevo reloj' } });
    fireEvent.click(button);
    await waitFor(() => expect(publish).toHaveBeenCalledTimes(1));
    expect(publish.mock.calls[0][0]).toBe('tiktok');
    expect(publish.mock.calls[0][1]).toMatchObject({ jobId: 'job-1', title: 'Reloj', caption: 'Nuevo reloj' });
    expect(await screen.findByRole('link', { name: 'Publicado · Ver en TikTok' })).toHaveAttribute('href', 'https://www.tiktok.com/@marca/video/1');
  });

  it('sin redes conectadas, lleva a Nexus', async () => {
    vi.spyOn(socialApi, 'networks').mockResolvedValue({ networks: [{ id: 'tiktok', name: 'TikTok', status: 'disconnected' }] });
    mount();
    fireEvent.click(screen.getByRole('button', { name: 'Publicar' }));
    expect(await screen.findByText(/Aún no tienes ninguna red conectada/)).toBeInTheDocument();
  });
});
