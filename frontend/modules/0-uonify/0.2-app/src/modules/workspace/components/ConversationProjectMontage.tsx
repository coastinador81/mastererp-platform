import { useWorkspaceStore } from '../hooks/workspaceStore';
import { clipMediaUrl } from '../api/estudioClip';
import type { EstudioMontageNote } from '../model/estudioMontageNote';
import { EstudioProjectMontage } from './views/EstudioProjectMontage';

const refreshHistory = () => useWorkspaceStore.getState().retryHistory?.();

/**
 * El vídeo unido de un proyecto dentro de la conversación (16-12-2026): mientras se une, Uony enseña sus pasos y las
 * escenas que va usando; al terminar, el reproductor. Al acabar se relee el hilo para que su texto diga «Ya he unido…».
 */
export function ConversationProjectMontage({ note }: { note: EstudioMontageNote }) {
  const scenes = note.scenes.map(scene => ({ title: scene.title, thumb: { url: clipMediaUrl(scene.jobId), kind: scene.kind } }));
  return (
    <div className="conversation-project-montage" aria-label={`Vídeo unido: ${note.title}`}>
      <EstudioProjectMontage montageId={note.montageId} scenes={scenes} withAudio={note.withAudio} onSettled={refreshHistory} />
    </div>
  );
}
