import { useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { Pencil } from 'lucide-react';
import { currentAccountEmail } from '@/modules/auth';
import { api, errorMessage } from '@/shared/api/client';
import { USE_MOCKS } from '@/shared/api/config';
import { selectThread } from '../../hooks/actions';
import { useWorkspaceStore } from '../../hooks/workspaceStore';
import { recentThreads } from '../../model/navigation';
import type { Thread } from '../../model/workspaceState';
import { DeleteWorkspaceItem } from './DeleteWorkspaceItem';

/**
 * Lista del panel «Hilos» (app-shell.js, `buildRecentList`): todos los hilos, del
 * más reciente al más antiguo. 17-12-2026 (dueño): cada hilo se puede renombrar con el lápiz, además de borrarlo.
 */
function ThreadButton({ thread, active }: { thread: Thread; active: boolean }) {
  const [editing, setEditing] = useState(false);
  return (
    <div className={`nav-item-row${active ? ' is-active' : ''}`}>
      {editing ? <RenameThread thread={thread} onDone={() => setEditing(false)} /> : (
        <button type="button" className={`thread-button${active ? ' is-active' : ''}`} data-action="thread" data-value={thread.id} aria-current={active ? 'true' : undefined} onClick={() => selectThread(thread.id)}>
          <span className="thread-icon" aria-hidden="true" />
          <span className="item-label">{thread.title}</span>
        </button>
      )}
      {!USE_MOCKS && !editing ? (
        <button type="button" className="nav-item-delete nav-item-rename" aria-label={`Renombrar hilo: ${thread.title}`} title="Renombrar hilo"
          onClick={() => setEditing(true)}><Pencil size={14} aria-hidden="true" /></button>
      ) : null}
      <DeleteWorkspaceItem kind="thread" id={thread.id} name={thread.title} />
    </div>
  );
}

function RenameThread({ thread, onDone }: { thread: Thread; onDone: () => void }) {
  const cache = useQueryClient();
  const [title, setTitle] = useState(thread.title);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const save = async () => {
    const next = title.replace(/\s+/g, ' ').trim().slice(0, 70);
    if (!next || next === thread.title) { onDone(); return; }
    setSaving(true); setError('');
    try {
      await api.patch(`/uony/threads/${encodeURIComponent(thread.id)}`, { title: next });
      useWorkspaceStore.getState().updateThread(thread.id, { title: next });
      cache.setQueriesData<{ threads: Thread[] }>({ queryKey: ['uony-threads', currentAccountEmail()] },
        old => old && ({ ...old, threads: old.threads.map(item => (item.id === thread.id ? { ...item, title: next } : item)) }));
      onDone();
    } catch (cause) {
      setError(errorMessage(cause, 'No se ha podido renombrar. Inténtalo de nuevo.'));
    } finally {
      setSaving(false);
    }
  };
  return (
    <form className="nav-rename" onSubmit={event => { event.preventDefault(); void save(); }}>
      <input aria-label="Nuevo nombre del hilo" value={title} maxLength={70} disabled={saving} autoFocus
        onChange={event => setTitle(event.target.value)} onBlur={() => { if (!saving) void save(); }}
        onKeyDown={event => { if (event.key === 'Escape') { event.preventDefault(); onDone(); } }} />
      {error ? <span role="alert" className="nav-delete-error">{error}</span> : null}
    </form>
  );
}

export function RecentThreads({ projectId = null }: { projectId?: string | null }) {
  const threads = useWorkspaceStore(state => state.threads);
  const activeThreadId = useWorkspaceStore(state => state.activeThreadId);
  const visible = threads.filter(thread => (thread.projectId ?? null) === projectId);
  if (!visible.length) return <p className="navigation-empty">Aún no hay hilos. Escribe un mensaje para empezar.</p>;
  return (
    <>
      {recentThreads({ threads: visible }).map(thread => <ThreadButton key={thread.id} thread={thread} active={thread.id === activeThreadId} />)}
    </>
  );
}
