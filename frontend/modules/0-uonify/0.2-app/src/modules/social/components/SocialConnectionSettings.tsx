import { useEffect, useRef, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { errorMessage } from '@/shared/api/client';
import { currentAccountEmail } from '@/modules/auth';
import { socialApi, type SocialNetwork, type SocialNetworkId } from '../api/socialApi';

export const SOCIAL_NETWORK_IDS: readonly SocialNetworkId[] = ['youtube', 'tiktok', 'instagram', 'facebook', 'threads', 'linkedin', 'x'];

/** Estado de las redes del cliente; lo comparten Nexus y el menú «Publicar» de Estudio. */
export function useSocialNetworks() {
  const account = currentAccountEmail() ?? '';
  return useQuery({ queryKey: ['social-networks', account], queryFn: ({ signal }) => socialApi.networks(signal), retry: false, staleTime: 0 });
}

const DOES: Record<SocialNetworkId, string> = {
  youtube: 'Publica en tu canal de YouTube los vídeos que crees en Estudio.',
  tiktok: 'Publica en tu cuenta de TikTok los vídeos que crees en Estudio.',
  instagram: 'Publica como Reel en la cuenta profesional de Instagram de tu marca.',
  facebook: 'Publica tus vídeos en la página de Facebook de tu empresa.',
  threads: 'Publica tus vídeos en tu perfil de Threads.',
  linkedin: 'Publica tus vídeos en tu perfil de LinkedIn.',
  x: 'Publica tus vídeos en tu cuenta de X.',
};
const PERMISSIONS: Record<SocialNetworkId, string[]> = {
  youtube: ['Ver el nombre de tu canal', 'Subir los vídeos que tú publiques desde Uonify'],
  tiktok: ['Ver tu nombre de usuario', 'Publicar los vídeos que tú elijas'],
  instagram: ['Ver tus páginas y su cuenta de Instagram profesional', 'Publicar los Reels que tú elijas'],
  facebook: ['Ver tus páginas', 'Publicar en tu página los vídeos que tú elijas'],
  threads: ['Ver tu perfil', 'Publicar los vídeos que tú elijas'],
  linkedin: ['Ver tu nombre y foto', 'Publicar en tu nombre lo que tú elijas'],
  x: ['Ver tu cuenta', 'Publicar los vídeos que tú elijas'],
};
const FLOW_ERRORS: Record<string, string> = {
  denied: 'No se concedió el permiso. Puedes volver a intentarlo cuando quieras.',
  no_page: 'Tu cuenta no administra ninguna página de Facebook. Crea o elige una página y vuelve a conectar.',
  no_instagram: 'No encontramos una cuenta profesional de Instagram enlazada a tu página de Facebook.',
  no_channel: 'Tu cuenta de Google no tiene canal de YouTube. Crea el canal y vuelve a conectar.',
};

interface Props { network: SocialNetworkId }
/** Ficha de una red en Nexus: conectar en una ventana de la red, ver la cuenta y desconectar. */
export function SocialConnectionSettings({ network }: Props) {
  const state = useSocialNetworks();
  const cache = useQueryClient();
  const item: SocialNetwork | undefined = state.data?.networks?.find(entry => entry.id === network);
  const [busy, setBusy] = useState(false);
  const [waiting, setWaiting] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [message, setMessage] = useState('');
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  useEffect(() => () => clearTimeout(timer.current), []);
  const refresh = () => cache.invalidateQueries({ queryKey: ['social-networks'] });

  const connect = async () => {
    setBusy(true); setMessage('');
    const popup = window.open('', 'uonify-social', 'width=520,height=720');
    try {
      const { authUrl, flowId } = await socialApi.start(network);
      if (popup) popup.location.href = authUrl; else window.location.href = authUrl;
      setWaiting(true);
      const started = Date.now();
      const poll = async () => {
        try {
          const flow = await socialApi.flow(flowId);
          if (flow.status === 'pending' && Date.now() - started < 600_000) { timer.current = setTimeout(() => void poll(), 2000); return; }
          setWaiting(false); setBusy(false); await refresh();
          setMessage(flow.status === 'success' ? `${item?.name ?? 'La red'} se ha conectado.` : FLOW_ERRORS[flow.error ?? ''] ?? 'No se ha completado la conexión. Vuelve a intentarlo.');
        } catch (error) { setWaiting(false); setBusy(false); setMessage(errorMessage(error)); }
      };
      timer.current = setTimeout(() => void poll(), 2000);
    } catch (error) { popup?.close(); setBusy(false); setMessage(errorMessage(error)); }
  };
  const disconnect = async () => {
    setBusy(true); setMessage('');
    try { await socialApi.disconnect(network); await refresh(); setConfirm(false); setMessage('Red desconectada. Lo que ya publicaste sigue en la red.'); }
    catch (error) { setMessage(errorMessage(error)); }
    finally { setBusy(false); }
  };

  return <section className="nxs-connection-detail" aria-label={`Conexión de ${item?.name ?? network}`}>
    <p>{DOES[network]}</p>
    {state.isPending ? <p role="status">Comprobando tu conexión…</p> : state.isError || !item ? <p role="alert">No podemos comprobar la conexión. <button className="nxs-text-button" onClick={() => void state.refetch()}>Reintentar</button></p> : <>
      <div className="nxs-detail-status"><span>Estado</span><strong>{item.status === 'connected' ? 'Conectado' : item.status === 'reauthorize' ? 'Requiere autorización' : item.status === 'app_pending' ? 'En revisión por la red' : 'Sin conectar'}</strong></div>
      {item.account && <div className="nxs-detail-account"><span>Cuenta</span><strong>{item.account}</strong></div>}
      {item.privateOnly && item.status === 'connected' && <p className="nxs-detail-note">Mientras {item.name} revisa la app de Uonify, tus vídeos se publican en privado. Podrás hacerlos públicos desde {item.name}.{item.id === 'tiktok' ? ' Hasta entonces, tu cuenta de TikTok tiene que estar en privado.' : ''}</p>}
      <h3>Permisos que autorizas</h3><ul>{PERMISSIONS[network].map(text => <li key={text}>{text}.</li>)}</ul>
      <p className="nxs-detail-note">Uony nunca publica por su cuenta: cada publicación sale de tu clic en «Publicar».</p>
      {item.status === 'app_pending' ? <p className="nxs-detail-note">{item.name} está revisando la app de Uonify. Podrás conectarla en cuanto la apruebe.</p>
        : waiting ? <div className="nxs-detail-actions"><p role="status">Completa el permiso en la ventana de {item.name}. Volverás aquí automáticamente.</p></div>
        : item.status === 'connected' ? <div className="nxs-detail-actions">
          {confirm && <p>¿Desconectar {item.name}? Lo que ya publicaste se queda en la red.</p>}
          <button className="nxs-text-button" disabled={busy} onClick={() => confirm ? void disconnect() : setConfirm(true)}>{busy ? 'Desconectando…' : confirm ? 'Confirmar desconexión' : `Desconectar ${item.name}`}</button>
          {confirm && <button className="nxs-text-button" disabled={busy} onClick={() => setConfirm(false)}>Mantener conexión</button>}
        </div>
        : <div className="nxs-detail-actions"><button className="nxs-primary" disabled={busy} onClick={() => void connect()}>{item.status === 'reauthorize' ? `Volver a autorizar ${item.name}` : `Conectar ${item.name}`}</button></div>}
    </>}
    {message && <p role="status">{message}</p>}
  </section>;
}
