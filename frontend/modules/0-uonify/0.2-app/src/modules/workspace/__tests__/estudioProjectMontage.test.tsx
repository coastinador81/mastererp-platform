import { render, screen } from '@testing-library/react';
import type { EstudioMontageClient, MontageStatus } from '../api/estudioMontage';
import { EstudioProjectMontage, montageStep } from '../components/views/EstudioProjectMontage';

// «Vídeo unido» del proyecto (16-12-2026): Uony trabajando a la vista con los pasos reales y, al final, el reproductor.
const scenes = [{ title: 'Reloj girando' }, { title: 'Giro de muñeca' }];
const client = (value: MontageStatus): EstudioMontageClient => ({ status: vi.fn(async () => value), start: vi.fn(async () => value) });

it('el paso sale del servidor: escenas, voz y música, unir y guardar', () => {
  expect(montageStep({ state: 'running', step: 'preparando', piece: 1, pieceKind: 'video' })).toBe('escenas');
  expect(montageStep({ state: 'running', step: 'preparando', piece: 3, pieceKind: 'voice' })).toBe('audio');
  expect(montageStep({ state: 'running', step: 'montando' })).toBe('uniendo');
  expect(montageStep({ state: 'delivering', step: 'guardando' })).toBe('guardando');
});

it('mientras une enseña a Uony trabajando, la escena que entra y los pasos que faltan', async () => {
  const { container } = render(<EstudioProjectMontage montageId="m1" scenes={scenes} withAudio
    client={client({ state: 'running', step: 'preparando', piece: 2, pieces: 4, pieceKind: 'video' })} />);
  expect(await screen.findByText('Uony está uniendo tu vídeo')).toBeInTheDocument();
  expect(screen.getByText('Preparando tus escenas · Escena 2 de 2')).toBeInTheDocument();
  expect(screen.getByText('Poniendo tu voz y tu música')).toBeInTheDocument();
  expect(container.querySelectorAll('.estudio-montage-scenes li.is-in')).toHaveLength(1);
  expect(container.querySelector('.estudio-montage-scenes li.is-now')?.getAttribute('title')).toBe('Giro de muñeca');
  expect(screen.queryByRole('button', { name: 'Montar' })).toBeNull();
});

it('al terminar es solo el reproductor desde su Google Cloud, sin tarjeta de chat', async () => {
  const folder = 'https://console.cloud.google.com/storage/browser/b/montaje';
  const { container } = render(<EstudioProjectMontage montageId="m1" scenes={scenes} withAudio={false}
    client={client({ state: 'ready', hasMedia: true, folderUrl: folder, seconds: 12.5 })} />);
  expect(await screen.findByText('12,5 s · 720p · Montaje de Uonify')).toBeInTheDocument();
  expect(container.querySelector('video')?.getAttribute('src')).toContain('/uony/estudio/montages/m1/media');
  expect(screen.getByRole('link', { name: /Descargar/ }).getAttribute('href')).toContain('/montages/m1/media?download=1');
  expect(screen.getByRole('link', { name: /Abrir carpeta en Cloud/ }).getAttribute('href')).toBe(folder);
  expect(screen.queryByText(/Para montar/)).toBeNull();
});

it('avisa una sola vez cuando un montaje que se estaba uniendo termina', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  try {
    const status = vi.fn<EstudioMontageClient['status']>()
      .mockResolvedValueOnce({ state: 'running', step: 'montando' })
      .mockResolvedValue({ state: 'ready', hasMedia: true, seconds: 8 });
    const onSettled = vi.fn();
    render(<EstudioProjectMontage montageId="m1" scenes={scenes} withAudio={false} onSettled={onSettled}
      client={{ status, start: vi.fn() }} />);
    expect(await screen.findByText('Uony está uniendo tu vídeo')).toBeInTheDocument();
    await vi.advanceTimersByTimeAsync(2100);
    expect(await screen.findByText('8 s · 720p · Montaje de Uonify')).toBeInTheDocument();
    expect(onSettled).toHaveBeenCalledTimes(1);
  } finally {
    vi.useRealTimers();
  }
});

it('un montaje ya unido al abrirlo no avisa de nada', async () => {
  const onSettled = vi.fn();
  render(<EstudioProjectMontage montageId="m1" scenes={scenes} withAudio={false} onSettled={onSettled}
    client={client({ state: 'ready', hasMedia: true, seconds: 8 })} />);
  expect(await screen.findByText('8 s · 720p · Montaje de Uonify')).toBeInTheDocument();
  expect(onSettled).not.toHaveBeenCalled();
});
