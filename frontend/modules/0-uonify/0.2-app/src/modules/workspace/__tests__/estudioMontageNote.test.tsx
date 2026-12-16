import { render, screen } from '@testing-library/react';
import * as montage from '../api/estudioMontage';
import { ConversationProjectMontage } from '../components/ConversationProjectMontage';
import { estudioMontageOf } from '../model/estudioMontageNote';

// Aviso de Uony al unir un proyecto (16-12-2026): en la conversación, con los pasos y luego el vídeo unido.
const ID = '4a7b4ef0-e418-4a5b-a62e-fedac89abd88';
const note = { montageId: ID, title: 'Prueba de montaje', withAudio: true,
  scenes: [{ title: 'Reloj girando', kind: 'video', jobId: 'job-1' }, { title: 'Muñeca', kind: 'image', jobId: 'job-2' }] };

afterEach(() => vi.restoreAllMocks());

it('solo acepta un aviso de Uony bien formado', () => {
  expect(estudioMontageOf(note, 'assistant')).toEqual(note);
  expect(estudioMontageOf(note, 'user')).toBeUndefined();
  expect(estudioMontageOf({ ...note, montageId: 'no-es-un-id' }, 'assistant')).toBeUndefined();
  expect(estudioMontageOf({ ...note, scenes: [{ title: 'x', kind: 'gif', jobId: 'j' }] }, 'assistant')).toBeUndefined();
  expect(estudioMontageOf(undefined, 'assistant')).toBeUndefined();
});

it('en la conversación enseña a Uony uniendo, con las escenas del proyecto', async () => {
  vi.spyOn(montage.httpEstudioMontageClient, 'status').mockResolvedValue({ state: 'running', step: 'preparando', piece: 1, pieces: 3, pieceKind: 'video' });
  const { container } = render(<ConversationProjectMontage note={estudioMontageOf(note, 'assistant')!} />);
  expect(await screen.findByText('Uony está uniendo tu vídeo')).toBeInTheDocument();
  expect(screen.getByText('Poniendo tu voz y tu música')).toBeInTheDocument();
  expect(container.querySelector('.estudio-montage-scenes img')?.getAttribute('src')).toContain('job-2');
});
