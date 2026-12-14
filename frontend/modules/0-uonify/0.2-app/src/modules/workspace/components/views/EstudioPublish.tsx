import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router';
import { Send } from 'lucide-react';
import { errorMessage } from '@/shared/api/client';
import { socialApi, useSocialNetworks, type SocialNetwork, type SocialPublication } from '@/modules/social';

/**
 * «Publicar» de la pieza (boceto v3, paso 8, 14-12-2026). Lleva el vídeo terminado, que está en el Google Cloud del
 * cliente, a las redes que ha conectado en Nexus. Cada publicación sale del clic del cliente en «Publicar en <red>»;
 * Uony no publica. Las redes sin conectar llevan a Nexus; las que aún revisan la app de Uonify lo dicen. Amazon no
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
  return (
    <>
      <button type="button" className="estudio-secondary" aria-expanded={open} onClick={() => setOpen(value => !value)}>
        <Send size={14} strokeWidth={1.8} aria-hidden="true" /> Publicar
      </button>
      {open ? <EstudioPublishPanel jobId={jobId} title={title} onClose={() => setOpen(false)} /> : null}
    </>
  );
}

function EstudioPublishPanel({ jobId, title, onClose }: { jobId: string; title: string; onClose: () => void }) {
  const networks = useSocialNetworks();
  const [caption, setCaption] = useState('');
  const list = networks.data?.networks ?? [];
  const connected = list.filter(network => network.status === 'connected');
  const others = list.filter(network => network.status !== 'connected');
  return (
    <section className="estudio-publish" aria-label="Publicar la pieza">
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
              <label className="estudio-publish-caption">
                <span>Texto de la publicación (opcional)</span>
                <textarea value={caption} maxLength={2200} rows={3} onChange={event => setCaption(event.target.value)} />
              </label>
            ) : <p className="estudio-publish-note">Aún no tienes ninguna red conectada. Conéctalas en <Link to="/espacio/nexus">Nexus</Link>.</p>}
            <ul className="estudio-publish-list">
              {connected.map(network => <PublishRow key={network.id} network={network} jobId={jobId} title={title} caption={caption} />)}
              {others.map(network => (
                <li key={network.id} className="estudio-publish-row is-off">
                  <span>{network.name}</span>
                  {network.status === 'app_pending' ? <span className="estudio-publish-note">{network.name} está revisando la app de Uonify</span>
                    : <Link className="estudio-text-button" to="/espacio/nexus">{network.status === 'reauthorize' ? 'Volver a autorizar en Nexus' : 'Conectar en Nexus'}</Link>}
                </li>
              ))}
            </ul>
            <p className="estudio-publish-note">Uony nunca publica por su cuenta: cada publicación sale de tu clic.</p>
          </>
        )}
    </section>
  );
}

function PublishRow({ network, jobId, title, caption }: { network: SocialNetwork; jobId: string; title: string; caption: string }) {
  const [publication, setPublication] = useState<SocialPublication | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const alive = useRef(true);
  useEffect(() => () => { alive.current = false; if (timer.current) clearTimeout(timer.current); }, []);

  const follow = (id: string, attempt: number) => {
    socialApi.publication(id)
      .then(({ publication: next }) => {
        if (!alive.current) return;
        setPublication(next);
        if ((next.status === 'queued' || next.status === 'publishing') && attempt + 1 < MAX_POLLS) {
          timer.current = setTimeout(() => follow(id, attempt + 1), POLL_MS);
        }
      })
      .catch(() => { if (alive.current) timer.current = setTimeout(() => follow(id, attempt + 1), POLL_MS * 2); });
  };

  const publish = () => {
    if (busy || publication) return;
    setBusy(true);
    setError(null);
    socialApi.publish(network.id, { jobId, title, caption: caption.trim() || undefined, requestId: newRequestId() })
      .then(({ publication: started }) => {
        if (!alive.current) return;
        setPublication(started);
        follow(started.id, 0);
      })
      .catch(failure => { if (alive.current) setError(errorMessage(failure, `No se ha podido publicar en ${network.name}. Inténtalo de nuevo.`)); })
      .finally(() => { if (alive.current) setBusy(false); });
  };

  const status = publication?.status;
  return (
    <li className="estudio-publish-row">
      <span>{network.name}{network.account ? <small> · {network.account}</small> : null}</span>
      {status === 'published' ? (
        publication?.url ? <a className="estudio-text-button" href={publication.url} target="_blank" rel="noopener noreferrer">Publicado · Ver en {network.name}</a>
          : <span role="status">Publicado</span>
      ) : status === 'failed' ? (
        <span role="alert">{publication?.message ?? `No se pudo publicar en ${network.name}.`}</span>
      ) : status ? (
        <span role="status">Publicando…</span>
      ) : (
        <button type="button" className="estudio-primary" disabled={busy} onClick={publish}>
          {busy ? 'Publicando…' : `Publicar en ${network.name}`}
        </button>
      )}
      {network.privateOnly && !status ? <span className="estudio-publish-note">Se publicará en privado mientras {network.name} revisa la app.</span> : null}
      {error ? <span role="alert">{error}</span> : null}
    </li>
  );
}
