import { useState, type ReactNode } from 'react';
import clsx from 'clsx';
import { ArrowLeft, ArrowRight, GripVertical, Pencil, Sparkles } from 'lucide-react';
import { Icon } from '@/shared/ui';
import type { EstudioProject, EstudioProjectScene } from '../../api/estudioProjects';

/**
 * Fila de escenas del proyecto (pruebas del dueño, 17-12-2026): «quiero cambiar el orden de las escenas y editarlas».
 * Se arrastran para cambiar el orden (o con las flechas de la escena elegida, también con teclado); «Editar» cambia
 * su título y su indicación; una escena sin crear dice qué hacer y su «Crear esta escena» se lo pide a Uony en el
 * chat, que prepara la tarjeta con su precio (nada se crea ni se cobra sin el «Crear» del cliente).
 */
export interface SceneThumb { url: string; kind: 'video' | 'image' }

export function EstudioProjectScenes({ project, selectedId, busy, thumbOf, stateOf, onSelect, onReorder, onEdit, onCreate }: {
  project: EstudioProject;
  selectedId?: string;
  busy: boolean;
  thumbOf: (scene: EstudioProjectScene) => SceneThumb | null;
  stateOf: (scene: EstudioProjectScene) => string;
  onSelect: (sceneId: string) => void;
  onReorder: (sceneIds: string[]) => void;
  onEdit: (sceneId: string, fields: { title: string; direction: string }) => void;
  onCreate: (scene: EstudioProjectScene) => void;
}) {
  const scenes = project.scenes;
  const [dragging, setDragging] = useState<string | null>(null);
  const [over, setOver] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const selected = scenes.find(s => s.id === selectedId) ?? scenes[0];

  const move = (sceneId: string, to: number) => {
    const ids = scenes.map(s => s.id).filter(id => id !== sceneId);
    const at = Math.max(0, Math.min(ids.length, to));
    ids.splice(at, 0, sceneId);
    if (ids.join() !== scenes.map(s => s.id).join()) onReorder(ids);
  };
  const index = selected ? scenes.findIndex(s => s.id === selected.id) : -1;

  return (
    <>
      <ol className="estudio-project-scenes" aria-label="Escenas: arrástralas para cambiar el orden">
        {scenes.map((s, i) => {
          const thumb = thumbOf(s);
          return (
            <li key={s.id} draggable={!busy}
              className={clsx(dragging === s.id && 'is-dragging', over === s.id && dragging !== s.id && 'is-drop-target')}
              onDragStart={event => { setDragging(s.id); event.dataTransfer.effectAllowed = 'move'; event.dataTransfer.setData('text/plain', s.id); }}
              onDragOver={event => { if (dragging) { event.preventDefault(); setOver(s.id); } }}
              onDragLeave={() => setOver(current => (current === s.id ? null : current))}
              onDrop={event => { event.preventDefault(); if (dragging && dragging !== s.id) move(dragging, i); setDragging(null); setOver(null); }}
              onDragEnd={() => { setDragging(null); setOver(null); }}>
              <button type="button" className={clsx('estudio-project-scene', s.id === selected?.id && 'is-selected')}
                aria-current={s.id === selected?.id ? 'true' : undefined} onClick={() => { onSelect(s.id); setEditing(false); }}>
                <span className="estudio-project-thumb" aria-hidden="true">
                  {thumb?.kind === 'image' ? <img src={thumb.url} alt="" loading="lazy" draggable={false} />
                    : thumb ? <video src={`${thumb.url}#t=${s.trim?.inSec ?? 0.5}`} preload="metadata" muted playsInline />
                      : <Icon name={s.state === 'creandose' ? 'loader' : 'video'} size={20} />}
                  <GripVertical className="estudio-project-grip" size={15} aria-hidden="true" />
                </span>
                <span className="estudio-project-scene-text">
                  <strong>{s.position} · {s.title}</strong>
                  <small>{stateOf(s)}</small>
                  {s.elements.length ? <small className="estudio-project-scene-elements">{s.elements.map(e => e.name).join(' · ')}</small> : null}
                </span>
              </button>
            </li>
          );
        })}
      </ol>

      {selected ? (
        <div className="estudio-project-scene-actions" role="toolbar" aria-label={`Escena ${selected.position}`}>
          <span className="estudio-project-scene-name">Escena {selected.position}</span>
          <SceneButton label="Mover antes" disabled={busy || index <= 0} onClick={() => move(selected.id, index - 1)}>
            <ArrowLeft size={15} aria-hidden="true" /></SceneButton>
          <SceneButton label="Mover después" disabled={busy || index >= scenes.length - 1} onClick={() => move(selected.id, index + 1)}>
            <ArrowRight size={15} aria-hidden="true" /></SceneButton>
          <button type="button" className={clsx('estudio-secondary', editing && 'is-active')} aria-pressed={editing}
            onClick={() => setEditing(value => !value)}><Pencil size={14} aria-hidden="true" /> Editar</button>
          {!thumbOf(selected) && selected.state !== 'creandose' ? (
            <button type="button" className="estudio-primary" disabled={busy} onClick={() => onCreate(selected)}>
              <Sparkles size={14} aria-hidden="true" /> Crear esta escena
            </button>
          ) : null}
        </div>
      ) : null}

      {selected && editing ? (
        <SceneEditor key={selected.id} scene={selected} busy={busy}
          onCancel={() => setEditing(false)} onSave={fields => { onEdit(selected.id, fields); setEditing(false); }} />
      ) : null}
    </>
  );
}

function SceneButton({ label, disabled, onClick, children }: { label: string; disabled: boolean; onClick: () => void; children: ReactNode }) {
  return (
    <button type="button" className="estudio-icon-button" aria-label={label} title={label} disabled={disabled} onClick={onClick}>
      {children}
    </button>
  );
}

function SceneEditor({ scene, busy, onSave, onCancel }: {
  scene: EstudioProjectScene; busy: boolean;
  onSave: (fields: { title: string; direction: string }) => void; onCancel: () => void;
}) {
  const [title, setTitle] = useState(scene.title);
  const [direction, setDirection] = useState(scene.direction);
  const valid = title.trim().length > 0;
  return (
    <form className="estudio-project-panel estudio-project-scene-editor"
      onSubmit={event => { event.preventDefault(); if (valid) onSave({ title: title.trim(), direction: direction.trim() }); }}>
      <label>Título de la escena
        <input type="text" maxLength={80} value={title} onChange={event => setTitle(event.target.value)} />
      </label>
      <label>Qué pasa en la escena (lo que Uony usará al crearla)
        <textarea rows={3} maxLength={600} value={direction} onChange={event => setDirection(event.target.value)} />
      </label>
      <div className="estudio-actions">
        <button type="submit" className="estudio-primary" disabled={busy || !valid}>Guardar</button>
        <button type="button" className="estudio-secondary" onClick={onCancel}>Cancelar</button>
      </div>
    </form>
  );
}
