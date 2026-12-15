import { useEffect, useRef, useState, type Ref } from 'react';
import { Link } from 'react-router';
import { Send } from 'lucide-react';
import { errorMessage } from '@/shared/api/client';
import { socialApi, useSocialNetworks, type SocialNetwork, type SocialPublication } from '@/modules/social';

/**
 * «Publicar» de la pieza (boceto v3, paso 8, 14-12-2026). Lleva el vídeo terminado, que está en el Google Cloud del
 * cliente, a las redes que ha conectado en Nexus. El cliente marca en qué redes quiere publicarlo (15-12-2026: «si yo
 * elijo un vídeo para publicar, ¿dónde está ese selector?») y lo publica en todas con un solo clic; Uony no publica. Las redes sin conectar llevan a Nexus; las que aún revisan la app de Uonify lo dicen. Amazon no
 * sale: todavía no hay ruta para subir el vídeo a la ficha.
 */

/** El trabajo de la pieza, sacado de su URL de medios (/api/uony/estudio/clips/<jobId>/media). */
export function estudioJobIdOf(mediaUrl: string | undefined): string | null {
  const match = mediaUrl?.match(/\/estudio\/clips\/([^/?#]+)\/media/);
  return match ? decodeURIComponent(match[1]) : null;
}

const POLL_MS = 3000;
const MAX_POLLS = 100;

function newRequestId(): string {
  return typeof crypto !== 'undefined' && 'randomUUID' in crypto ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

export function EstudioPublishButton({ jobId, title }: { jobId: string; title: string }) {
  const [open, setOpen] = useState(false);
  const panel = useRef<HTMLElement>(null);
  // El panel se abre bajo los botones: se trae a la vista para que no quede escondido debajo del vídeo.
  useEffect(() => { if (open) panel.current?.scrollIntoView?.({ block: 'nearest', behavior: 'smooth' }); }, [open]);
  return (
    <>
      <button type="button" className="estudio-primary estudio-publish-open" aria-expanded={open} onClick={() => setOpen(value => !value)}>
        <Send size={14} strokeWidth={1.8} aria-hidden="true" /> Publicar en redes
      </button>
      {open ? <EstudioPublishPanel ref={panel} jobId={jobId} title={title} onClose={() => setOpen(false)} /> : null}
    </>
  );
}

type RowState = { busy: boolean; publication: SocialPublication | null; error: string | null };
const IDLE: RowState = { busy: false, publication: null, error: null };

function EstudioPublishPanel({ ref, jobId, title, onClose }: {
  ref?: Ref<HTMLElement>; jobId: string; title: string; onClose: () => void;
}) {
  const networks = useSocialNetworks();
  const [caption, setCaption] = useState('');
  const [chosen, setChosen] = useState<string[]>([]);
  const [rows, setRows] = useState<Record<string, RowState>>({});
  const timers = useRef<ReturnType<typeof setTimeout>[]>([]);
  const alive = useRef(true);
  useEffect(() => () => { alive.current = false; timers.current.forEach(clearTimeout); }, []);
  const list = networks.data?.networks ?? [];
  const connected = list.filter(network => network.status === 'connected');
  const others = list.filter(network => network.status !== 'connected');
  const patch = (id: string, change: Partial<RowState>) => {
    if (alive.current) setRows(current => ({ ...current, [id]: { ...(current[id] ?? IDLE), ...change } }));
  };
  const follow = (networkId: string, publicationId: string, attempt: number) => {
    socialApi.publication(publicationId)
      .then(({ publication: next }) => {
        patch(networkId, { publication: next });
        if ((next.status === 'queued' || next.status === 'publishing') && attempt + 1 < MAX_POLLS) {
          timers.current.push(setTimeout(() => follow(networkId, publicationId, attempt + 1), POLL_MS));
        }
      })
      .catch(() => { if (alive.current) timers.current.push(setTimeout(() => follow(networkId, publicationId, attempt + 1), POLL_MS * 2)); });
  };
  const started = (id: string) => !!rows[id]?.busy || !!rows[id]?.publication;
  const pending = chosen.filter(id => !started(id));
  const publishChosen = () => {
    const text = caption.trim() || undefined;
    for (const network of connected.filter(item => pending.includes(item.id))) {
      patch(network.id, { busy: true, error: null });
      socialApi.publish(network.id, { jobId, title, caption: text, requestId: newRequestId() })
        .then(({ publication }) => { patch(network.id, { busy: false, publication }); follow(network.id, publication.id, 0); })
        .catch(failure => patch(network.id, { busy: false, error: errorMessage(failure, `No se ha podido publicar en ${network.name}. Inténtalo de nuevo.`) }));
    }
  };
  const toggle = (id: string) => setChosen(current => current.includes(id) ? current.filter(item => item !== id) : [...current, id]);
  const label = pending.length === 0 ? 'Elige al menos una red'
    : pending.length === 1 ? `Publicar en ${connected.find(item => item.id === pending[0])?.name ?? 'la red'}`
      : `Publicar en ${pending.length} redes`;
  return (
    <section ref={ref} className="estudio-publish" aria-label="Publicar la pieza">
      <div className="estudio-publish-head">
        <h3>Publicar «{title}»</h3>
        <button type="button" className="estudio-text-button" onClick={onClose}>Cerrar</button>
      </div>
      {networks.isPending ? <p role="status">Comprobando tus redes…</p>
        : networks.isError ? (
          <p role="alert">No podemos comprobar tus redes. <button type="button" className="estudio-text-button" onClick={() => void networks.refetch()}>Reintentar</button></p>
        ) : (
          <>
            {connected.length ? (
              <>
                <fieldset className="estudio-publish-pick">
                  <legend>¿Dónde lo publicas?</legend>
                  <ul className="estudio-publish-list">
                    {connected.map(network => (
                      <PublishRow key={network.id} network={network} state={rows[network.id] ?? IDLE}
                        checked={chosen.includes(network.id)} onToggle={() => toggle(network.id)} />
                    ))}
                  </ul>
                </fieldset>
                <label className="estudio-publish-caption">
                  <span>Texto de la publicación (opcional)</span>
                  <textarea value={caption} maxLength={2200} rows={3} onChange={event => setCaption(event.target.value)} />
                </label>
                <button type="button" className="estudio-primary" disabled={pending.length === 0} onClick={publishChosen}>{label}</button>
              </>
            ) : <p className="estudio-publish-note">Aún no tienes ninguna red conectada. Conéctalas en <Link to="/espacio/nexus">Nexus</Link>.</p>}
            {others.length ? (
              <ul className="estudio-publish-list estudio-publish-others">
                {others.map(network => (
                  <li key={network.id} className="estudio-publish-row is-off">
                    <span>{network.name}</span>
                    {network.status === 'app_pending' ? <span className="estudio-publish-note">{network.name} está revisando la app de Uonify</span>
                      : <Link className="estudio-text-button" to="/espacio/nexus">{network.status === 'reauthorize' ? 'Volver a autorizar en Nexus' : 'Conectar en Nexus'}</Link>}
                  </li>
                ))}
              </ul>
            ) : null}
            <p className="estudio-publish-note">Uony nunca publica por su cuenta: cada publicación sale de tu clic.</p>
          </>
        )}
    </section>
  );
}

function PublishRow({ network, state, checked, onToggle }: {
  network: SocialNetwork; state: RowState; checked: boolean; onToggle: () => void;
}) {
  const { publication, busy, error } = state;
  const status = publication?.status;
  const locked = busy || !!status;
  return (
    <li className="estudio-publish-row">
      <label className="estudio-publish-check">
        <input type="checkbox" checked={checked} disabled={locked} onChange={onToggle} />
        <span>{network.name}{network.account ? <small> · {network.account}</small> : null}</span>
      </label>
      {status === 'published' ? (
        publication?.url ? <a className="estudio-text-button" href={publication.url} target="_blank" rel="noopener noreferrer">Publicado · Ver en {network.name}</a>
          : <span role="status">Publicado</span>
      ) : status === 'failed' ? (
        <span role="alert">{publication?.message ?? `No se pudo publicar en ${network.name}.`}</span>
      ) : status || busy ? <span role="status">Publicando…</span> : null}
      {network.privateOnly && !status ? <span className="estudio-publish-note">Saldrá en privado mientras {network.name} revisa la app.</span> : null}
      {error ? <span role="alert">{error}</span> : null}
    </li>
  );
}
