import { act, renderHook, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/shared/api/client';
import type { EstudioClipClient } from '../api/estudioClip';
import { useChatClip } from '../hooks/chatClip';
import type { EstudioCard } from '../model/estudioCard';

const QUOTE = '11111111-2222-4333-8444-555555555555';
const plan: EstudioCard = { kind: 'plan', threadId: 'estudio-clip:t1', title: 'Reloj', maxEur: '0,40', quoteId: QUOTE,
  meta: { format: 'Vídeo rápido', engineLabel: 'IA de Google' } };

function client(over: Partial<EstudioClipClient> = {}): EstudioClipClient {
  return {
    quote: vi.fn(), authorize: vi.fn(), confirm: vi.fn(), status: vi.fn(), latest: vi.fn(),
    quoteJob: vi.fn().mockResolvedValue({ quoteId: QUOTE, status: 'ready', jobId: 'job-1' }),
    preview: vi.fn().mockResolvedValue({ fileId: 'driveFile12345' }),
    cloud: vi.fn().mockResolvedValue({ mimeType: 'video/mp4', fileName: 'v.mp4',
      folderUrl: 'https://console.cloud.google.com/storage/browser/b/x?project=p', driveFileId: null }),
    ...over,
  } as EstudioClipClient;
}

describe('pieza desde el Google Cloud del cliente', () => {
  it('se enseña al momento desde Cloud, sin subir a Drive', async () => {
    const c = client();
    const { result } = renderHook(() => useChatClip({ plan, quoteId: QUOTE, client: c }));
    await waitFor(() => expect(result.current.phase).toBe('ready'));
    expect(result.current.card?.mediaUrl).toBe('/api/uony/estudio/clips/job-1/media');
    expect(result.current.card?.downloadUrl).toBe('/api/uony/estudio/clips/job-1/media?download=1&title=Reloj');
    expect(result.current.card?.cloudFolderUrl).toContain('console.cloud.google.com');
    expect(result.current.card?.mediaKind).toBe('video');
    expect(c.preview).not.toHaveBeenCalled();
  });

  it('«Guardar en Drive» solo copia cuando el cliente lo pulsa', async () => {
    const c = client();
    const { result } = renderHook(() => useChatClip({ plan, quoteId: QUOTE, client: c }));
    await waitFor(() => expect(result.current.phase).toBe('ready'));
    act(() => result.current.saveToDrive());
    await waitFor(() => expect(result.current.card?.previewFileId).toBe('driveFile12345'));
    expect(c.preview).toHaveBeenCalledTimes(1);
  });

  it('si Cloud falla sin pedir reconexión, sigue el camino de Drive', async () => {
    const c = client({ cloud: vi.fn().mockRejectedValue(new Error('x')) });
    const { result } = renderHook(() => useChatClip({ plan, quoteId: QUOTE, client: c }));
    await waitFor(() => expect(result.current.phase).toBe('ready'));
    expect(result.current.card?.previewFileId).toBe('driveFile12345');
    expect(result.current.card?.mediaUrl).toBeUndefined();
  });

  it('con el permiso de Google caducado pide volver a conectar Google (14-12)', async () => {
    const c = client({ cloud: vi.fn().mockRejectedValue(new ApiError(409, { error: 'cloud_not_ready', message: 'Tu permiso de Google Cloud ha caducado.' })) });
    const { result } = renderHook(() => useChatClip({ plan, quoteId: QUOTE, client: c }));
    await waitFor(() => expect(result.current.phase).toBe('delivering'));
    expect(result.current.needsGoogle).toBe(true);
    expect(c.preview).not.toHaveBeenCalled();
  });
});
