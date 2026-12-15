import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { describe, expect, it, vi } from 'vitest';
import { socialApi, type SocialNetworkId } from '@/modules/social';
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

  it('elige las redes con casillas y publica en todas con un solo clic, siguiendo cada una hasta su enlace', async () => {
    vi.spyOn(socialApi, 'networks').mockResolvedValue({ networks: [
      { id: 'tiktok', name: 'TikTok', status: 'connected', account: '@marca', privateOnly: true },
      { id: 'x', name: 'X', status: 'connected', account: '@marca' },
      { id: 'linkedin', name: 'LinkedIn', status: 'connected' },
      { id: 'youtube', name: 'YouTube', status: 'app_pending' },
      { id: 'threads', name: 'Threads', status: 'disconnected' },
    ] });
    const publish = vi.spyOn(socialApi, 'publish').mockImplementation(async network => ({ publication: { id: `p-${network}`, network, status: 'queued' } }));
    vi.spyOn(socialApi, 'publication').mockImplementation(async id => ({ publication: { id, network: id.slice(2) as SocialNetworkId, status: 'published', url: `https://example.com/${id}` } }));
    mount();
    fireEvent.click(screen.getByRole('button', { name: 'Publicar en redes' }));
    const go = await screen.findByRole('button', { name: 'Elige al menos una red' });
    expect(go).toBeDisabled();
    expect(screen.getByText(/YouTube está revisando la app de Uonify/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Conectar en Nexus' })).toHaveAttribute('href', '/espacio/nexus');
    expect(screen.getByText(/Saldrá en privado mientras TikTok/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('checkbox', { name: /TikTok/ }));
    expect(screen.getByRole('button', { name: 'Publicar en TikTok' })).toBeEnabled();
    fireEvent.click(screen.getByRole('checkbox', { name: /^X/ }));
    expect(publish).not.toHaveBeenCalled();
    fireEvent.change(screen.getByRole('textbox'), { target: { value: 'Nuevo reloj' } });
    fireEvent.click(screen.getByRole('button', { name: 'Publicar en 2 redes' }));
    await waitFor(() => expect(publish).toHaveBeenCalledTimes(2));
    expect(publish.mock.calls.map(call => call[0]).sort()).toEqual(['tiktok', 'x']);
    expect(publish.mock.calls[0][1]).toMatchObject({ jobId: 'job-1', title: 'Reloj', caption: 'Nuevo reloj' });
    expect(await screen.findByRole('link', { name: 'Publicado · Ver en TikTok' })).toHaveAttribute('href', 'https://example.com/p-tiktok');
    expect(await screen.findByRole('link', { name: 'Publicado · Ver en X' })).toBeInTheDocument();
    expect(screen.getByRole('checkbox', { name: /TikTok/ })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Elige al menos una red' })).toBeDisabled();
  });

  it('sin redes conectadas, lleva a Nexus', async () => {
    vi.spyOn(socialApi, 'networks').mockResolvedValue({ networks: [{ id: 'tiktok', name: 'TikTok', status: 'disconnected' }] });
    mount();
    fireEvent.click(screen.getByRole('button', { name: 'Publicar en redes' }));
    expect(await screen.findByText(/Aún no tienes ninguna red conectada/)).toBeInTheDocument();
  });
});
