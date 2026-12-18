import { useId, useMemo, useRef, useState, type FormEvent } from 'react';
import clsx from 'clsx';
import { useQuery } from '@tanstack/react-query';
import { Mic, Pause, Play, Upload, X } from 'lucide-react';
import { errorMessage } from '@/shared/api/client';
import { Button, Dialog } from '@/shared/ui';
import { estudioElementHandle } from '../../api/estudioElements';
import {
  CLONE_ACCEPT, CLONE_MAX_FILES, CLONE_MAX_MB, chooseVoice, cloneVoice, listLibraryVoices, saveMusic,
  type EstudioSound, type EstudioSoundKind,
} from '../../api/estudioSounds';

export interface MusicPiece { quoteId: string; title: string }

/**
 * «Nueva voz» / «Nueva música» (18-12-2026). Voz: elegir una de las voces disponibles (con su muestra) o clonar una
 * subiendo de 1 a 5 audios y confirmando que se tienen sus derechos. Música: guardar con un nombre una música ya creada.
 * Se monta al abrirse: cada apertura empieza en blanco.
 */
export function EstudioSoundDialog({ kind, musicPieces, onClose, onCreated }: {
  kind: EstudioSoundKind;
  musicPieces: readonly MusicPiece[];
  onClose: () => void;
  onCreated: (sound: EstudioSound) => void;
}) {
  const ids = useId();
  const [mode, setMode] = useState<'library' | 'clone'>('library');
  const [name, setName] = useState('');
  const [voiceId, setVoiceId] = useState<string | null>(null);
  const [quoteId, setQuoteId] = useState<string | null>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [rights, setRights] = useState(false);
  const [search, setSearch] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [playing, setPlaying] = useState<string | null>(null);
  const audio = useRef<HTMLAudioElement | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const voices = useQuery({ queryKey: ['estudio', 'sounds', 'library'], queryFn: ({ signal }) => listLibraryVoices(signal),
    enabled: kind === 'voice', staleTime: 60_000 });
  const shown = useMemo(() => {
    const q = search.trim().toLocaleLowerCase('es');
    return (voices.data ?? []).filter(v => !q || `${v.name} ${v.description}`.toLocaleLowerCase('es').includes(q));
  }, [voices.data, search]);

  const play = (id: string, url: string | null) => {
    audio.current?.pause();
    if (!url || playing === id) { setPlaying(null); return; }
    const player = new Audio(url);
    player.onended = () => setPlaying(null);
    audio.current = player;
    setPlaying(id);
    void player.play().catch(() => setPlaying(null));
  };
  const close = () => { audio.current?.pause(); if (!saving) onClose(); };
  const addFiles = (list: FileList | null) => {
    if (!list) return;
    const picked = [...list].filter(file => file.size <= CLONE_MAX_MB * 1024 * 1024);
    if (picked.length < list.length) setError(`Cada audio puede ocupar como máximo ${CLONE_MAX_MB} MB.`);
    setFiles(current => [...current, ...picked].slice(0, CLONE_MAX_FILES));
    if (input.current) input.current.value = '';
  };

  const problem = (): string | null => {
    if (!name.trim()) return 'Escribe un nombre.';
    if (kind === 'music') return quoteId ? null : 'Elige una de tus músicas.';
    if (mode === 'library') return voiceId ? null : 'Elige una voz.';
    if (!files.length) return 'Sube al menos un audio con la voz.';
    return rights ? null : 'Confirma que tienes los derechos de esta voz.';
  };
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const issue = problem();
    if (issue) { setError(issue); return; }
    setSaving(true); setError(null); audio.current?.pause();
    try {
      const created = kind === 'music' ? await saveMusic(name, quoteId!)
        : mode === 'library' ? await chooseVoice(name, voiceId!) : await cloneVoice(name, files);
      onCreated(created);
    } catch (failure) {
      setError(errorMessage(failure));
      setSaving(false);
    }
  };

  const title = kind === 'voice' ? 'Nueva voz' : 'Nueva música';
  return (
    <Dialog open onClose={close} dismissible={!saving} title={title} className="estudio-element-dialog estudio-sound-dialog"
      description={kind === 'voice' ? 'Úsala en cualquier vídeo por su nombre o dásela a un personaje.' : 'Úsala de fondo en cualquier vídeo por su nombre.'}
      footer={(
        <>
          <Button variant="outline" onClick={close} disabled={saving}>Cancelar</Button>
          <Button variant="primary" type="submit" form={`${ids}-form`} loading={saving} disabled={saving}>
            {saving && mode === 'clone' && kind === 'voice' ? 'Clonando la voz…' : kind === 'voice' ? 'Guardar voz' : 'Guardar música'}
          </Button>
        </>
      )}>
      <form id={`${ids}-form`} className="estudio-element-form" noValidate onSubmit={event => void submit(event)}>
        {error ? <p className="estudio-element-alert" role="alert">{error}</p> : null}
        {kind === 'voice' ? (
          <div className="estudio-element-types" role="group" aria-label="Cómo quieres la voz">
            <button type="button" className={clsx('estudio-element-type', mode === 'library' && 'is-selected')} aria-pressed={mode === 'library'}
              disabled={saving} onClick={() => { setMode('library'); setError(null); }}>Elegir una voz</button>
            <button type="button" className={clsx('estudio-element-type', mode === 'clone' && 'is-selected')} aria-pressed={mode === 'clone'}
              disabled={saving} onClick={() => { setMode('clone'); setError(null); }}><Mic size={14} aria-hidden="true" /> Clonar una voz</button>
          </div>
        ) : null}

        <div className="estudio-element-field">
          <label htmlFor={`${ids}-name`}>Nombre</label>
          <input id={`${ids}-name`} type="text" value={name} maxLength={120} autoComplete="off" disabled={saving} data-autofocus
            onChange={event => { setName(event.target.value.replace(/^@+/, '')); setError(null); }} />
          {name.trim() ? <p className="estudio-element-hint">En el chat: {estudioElementHandle(name.trim())}</p> : null}
        </div>

        {kind === 'music' ? (
          <fieldset>
            <legend>Tus músicas</legend>
            {musicPieces.length ? (
              <ul className="estudio-sound-options">
                {musicPieces.map(piece => (
                  <li key={piece.quoteId}>
                    <button type="button" className={clsx('estudio-sound-option', quoteId === piece.quoteId && 'is-selected')}
                      aria-pressed={quoteId === piece.quoteId} disabled={saving}
                      onClick={() => { setQuoteId(piece.quoteId); if (!name.trim()) setName(piece.title); setError(null); }}>
                      <strong>{piece.title}</strong>
                    </button>
                  </li>
                ))}
              </ul>
            ) : <p className="estudio-element-hint">Aún no tienes músicas creadas. Pídele una a Uony en el chat y vuelve aquí para guardarla.</p>}
          </fieldset>
        ) : mode === 'library' ? (
          <fieldset>
            <legend>Voces disponibles</legend>
            <input type="search" className="estudio-sound-search" placeholder="Buscar voz" aria-label="Buscar voz" value={search}
              onChange={event => setSearch(event.target.value)} disabled={saving} />
            {voices.isPending ? <p className="estudio-element-hint" role="status">Buscando voces…</p>
              : voices.isError ? <p className="estudio-element-error" role="alert">{errorMessage(voices.error)}</p> : (
                <ul className="estudio-sound-options">
                  {shown.map(voice => (
                    <li key={voice.voiceId}>
                      <button type="button" className={clsx('estudio-sound-option', voiceId === voice.voiceId && 'is-selected')}
                        aria-pressed={voiceId === voice.voiceId} disabled={saving}
                        onClick={() => { setVoiceId(voice.voiceId); if (!name.trim()) setName(voice.name.split(' - ')[0]); setError(null); }}>
                        <strong>{voice.name}</strong>
                        {voice.category === 'cloned' ? <small>Clonada</small> : null}
                        {voice.description ? <small>{voice.description}</small> : null}
                      </button>
                      {voice.previewUrl ? (
                        <button type="button" className="estudio-sound-play" aria-label={playing === voice.voiceId ? `Parar ${voice.name}` : `Escuchar ${voice.name}`}
                          onClick={() => play(voice.voiceId, voice.previewUrl)}>
                          {playing === voice.voiceId ? <Pause size={14} aria-hidden="true" /> : <Play size={14} aria-hidden="true" />}
                        </button>
                      ) : null}
                    </li>
                  ))}
                </ul>
              )}
          </fieldset>
        ) : (
          <fieldset>
            <legend>Audios con la voz <span>· de 1 a {CLONE_MAX_FILES}</span></legend>
            {files.length ? (
              <ul className="estudio-sound-files">
                {files.map((file, index) => (
                  <li key={`${file.name}-${index}`}>
                    <span>{file.name}</span>
                    <button type="button" className="estudio-element-photo-remove" disabled={saving} aria-label={`Quitar ${file.name}`}
                      onClick={() => setFiles(current => current.filter((_, i) => i !== index))}><X size={14} aria-hidden="true" /></button>
                  </li>
                ))}
              </ul>
            ) : null}
            <input ref={input} className="sr-only" type="file" accept={CLONE_ACCEPT} multiple tabIndex={-1} aria-hidden="true"
              onChange={event => addFiles(event.target.files)} />
            <button type="button" className="estudio-element-upload" disabled={saving || files.length >= CLONE_MAX_FILES} onClick={() => input.current?.click()}>
              <Upload size={16} strokeWidth={1.8} aria-hidden="true" /> Subir audio
            </button>
            <p className="estudio-element-hint">MP3, WAV o M4A, hasta {CLONE_MAX_MB} MB cada uno. Mejor 1 o 2 minutos de voz clara, sin música de fondo.</p>
            <label className="estudio-sound-rights">
              <input type="checkbox" checked={rights} disabled={saving} onChange={event => { setRights(event.target.checked); setError(null); }} />
              <span>Tengo los derechos de esta voz: es mía, tengo el permiso de la persona o la creé y pagué con IA.</span>
            </label>
          </fieldset>
        )}
      </form>
    </Dialog>
  );
}
