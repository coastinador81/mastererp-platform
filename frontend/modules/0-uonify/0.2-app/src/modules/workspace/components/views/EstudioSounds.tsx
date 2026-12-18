import { useCallback, useEffect, useState } from 'react';
import { USE_MOCKS } from '@/shared/api/config';
import { AudioLines, Music, Trash2 } from 'lucide-react';
import { errorMessage } from '@/shared/api/client';
import { estudioElementHandle } from '../../api/estudioElements';
import { listEstudioSounds, removeSound, type EstudioSound, type EstudioSoundKind } from '../../api/estudioSounds';

/** Aviso para que toda lista de voces y músicas abierta se vuelva a leer (tras crear o borrar). */
export const ESTUDIO_SOUNDS_CHANGED = 'uonify:estudio-sounds-changed';
export const announceSoundsChanged = () => window.dispatchEvent(new Event(ESTUDIO_SOUNDS_CHANGED));

interface SoundsState { data: EstudioSound[] | undefined; isPending: boolean; isError: boolean; refetch: () => void }

/** Voces y músicas del cliente. Con datos simulados la lista queda vacía. Cada lectura cancela la anterior. */
export function useEstudioSounds(): SoundsState {
  const [round, setRound] = useState(0);
  const [state, setState] = useState<{ round: number; data?: EstudioSound[]; failed: boolean } | null>(null);
  const refetch = useCallback(() => setRound(value => value + 1), []);
  useEffect(() => {
    if (USE_MOCKS || typeof window === 'undefined') return undefined;
    const controller = new AbortController();
    listEstudioSounds(controller.signal).then(
      data => { if (!controller.signal.aborted) setState({ round, data, failed: false }); },
      () => { if (!controller.signal.aborted) setState(previous => ({ round, data: previous?.data, failed: true })); },
    );
    return () => controller.abort();
  }, [round]);
  useEffect(() => {
    window.addEventListener(ESTUDIO_SOUNDS_CHANGED, refetch);
    return () => window.removeEventListener(ESTUDIO_SOUNDS_CHANGED, refetch);
  }, [refetch]);
  if (USE_MOCKS) return { data: [], isPending: false, isError: false, refetch };
  return { data: state?.data, isPending: !state?.data && !state?.failed, isError: !!state?.failed && !state.data, refetch };
}

const SOURCE: Record<EstudioSound['source'], string> = { clone: 'Voz clonada', library: 'Voz', piece: 'Música' };

/** Voces o Músicas guardadas (18-12-2026): tarjetas con su @nombre, qué personajes la usan y borrar. */
export function EstudioSoundsGrid({ kind, onNew }: { kind: EstudioSoundKind; onNew: () => void }) {
  const sounds = useEstudioSounds();
  const [asking, setAsking] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const shown = (sounds.data ?? []).filter(sound => sound.kind === kind);
  const remove = async (sound: EstudioSound) => {
    setBusy(true); setError(null);
    try { await removeSound(sound.id); setAsking(null); announceSoundsChanged(); }
    catch (failure) { setError(errorMessage(failure)); }
    finally { setBusy(false); }
  };
  if (sounds.isPending) return <p className="estudio-library-note" role="status">Buscando tus {kind === 'voice' ? 'voces' : 'músicas'}…</p>;
  if (sounds.isError) return <div className="estudio-elements-empty" role="status"><p>No se han podido cargar.</p><button type="button" className="estudio-secondary" onClick={sounds.refetch}>Reintentar</button></div>;
  if (!shown.length) {
    return (
      <div className="estudio-elements-empty">
        <h3>{kind === 'voice' ? 'Aún no tienes voces' : 'Aún no tienes músicas'}</h3>
        <p>{kind === 'voice' ? 'Elige una voz o clona la tuya y úsala por su nombre en cualquier vídeo.' : 'Guarda una música que hayas creado y úsala de fondo en otros vídeos.'}</p>
        <button type="button" className="estudio-secondary" onClick={onNew}>{kind === 'voice' ? 'Nueva voz' : 'Nueva música'}</button>
      </div>
    );
  }
  const Icon = kind === 'voice' ? AudioLines : Music;
  return (
    <>
      {error ? <p className="estudio-element-alert" role="alert">{error}</p> : null}
      <ul className="estudio-elements-grid estudio-sounds-grid">
        {shown.map(sound => (
          <li key={sound.id} className="estudio-element-card estudio-sound-card">
            <span className="estudio-sound-cover" aria-hidden="true"><Icon size={28} strokeWidth={1.4} /></span>
            <strong>{sound.name}</strong>{' '}
            <small>{SOURCE[sound.source]}{sound.characters?.length ? ` · voz de ${sound.characters.join(', ')}` : ''}</small>{' '}
            <small className="estudio-element-handle">{estudioElementHandle(sound.name)}</small>
            {asking === sound.id ? (
              <span className="estudio-sound-ask">
                <span>¿Borrar {sound.kind === 'voice' ? 'esta voz' : 'esta música'}?</span>
                <button type="button" className="estudio-danger" disabled={busy} onClick={() => void remove(sound)}>{busy ? 'Borrando…' : 'Sí'}</button>
                <button type="button" className="estudio-secondary" disabled={busy} onClick={() => setAsking(null)}>No</button>
              </span>
            ) : (
              <button type="button" className="estudio-sound-remove" aria-label={`Borrar ${sound.name}`} onClick={() => setAsking(sound.id)}>
                <Trash2 size={14} strokeWidth={1.8} aria-hidden="true" />
              </button>
            )}
          </li>
        ))}
      </ul>
    </>
  );
}
