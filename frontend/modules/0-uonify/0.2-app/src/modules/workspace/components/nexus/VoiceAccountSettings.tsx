import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { errorMessage } from '@/shared/api/client';
import { connectOwnVoiceAccount, disconnectOwnVoiceAccount, getVoiceConnection, listLibraryVoices } from '../../api/estudioSounds';

export const VOICE_CONNECTION_KEY = ['nexus', 'elevenlabs'] as const;

/**
 * ElevenLabs en Nexus (18-12-2026): por defecto Estudio usa la cuenta de Uonify; aquí el cliente puede conectar su
 * propia cuenta pegando su clave de API. Se comprueba antes de guardarla, se guarda cifrada y nunca se vuelve a
 * enseñar. Sus voces clonadas y las que añada en ElevenLabs aparecen entonces en Estudio › Elementos › Voces.
 */
export function VoiceAccountSettings() {
  const client = useQueryClient();
  const state = useQuery({ queryKey: VOICE_CONNECTION_KEY, queryFn: ({ signal }) => getVoiceConnection(signal), staleTime: 60_000 });
  const voices = useQuery({ queryKey: ['nexus', 'elevenlabs', 'voices', state.data?.mode], enabled: state.data?.ready === true,
    queryFn: ({ signal }) => listLibraryVoices(signal), staleTime: 60_000 });
  const [key, setKey] = useState('');
  const [confirm, setConfirm] = useState(false);
  const refresh = (data: unknown) => { client.setQueryData(VOICE_CONNECTION_KEY, data); void client.invalidateQueries({ queryKey: ['nexus', 'elevenlabs', 'voices'] }); };
  const connect = useMutation({ mutationFn: () => connectOwnVoiceAccount(key), onSuccess: data => { setKey(''); refresh(data); } });
  const disconnect = useMutation({ mutationFn: disconnectOwnVoiceAccount, onSuccess: data => { setConfirm(false); refresh(data); } });
  const own = state.data?.mode === 'own';
  const busy = connect.isPending || disconnect.isPending;
  return <section className="nxs-connection-detail" aria-label="Conexión de ElevenLabs">
    <p>Voces, voces clonadas y música para los vídeos de Estudio.</p>
    {state.isPending ? <p role="status">Comprobando la conexión…</p> : state.isError ? <p role="alert">No podemos comprobar la conexión. <button className="nxs-text-button" onClick={() => void state.refetch()}>Reintentar</button></p> : <>
      <div className="nxs-detail-status"><span>Estado</span><strong>{state.data.ready ? 'Conectado' : 'Sin conectar'}</strong></div>
      <div className="nxs-detail-account"><span>Cuenta en uso</span><strong>{own ? `Tu cuenta de ElevenLabs${state.data.tier ? ` (plan ${state.data.tier})` : ''}` : 'Incluida en Uonify'}</strong></div>
      {own && state.data.creditsLeft !== null && <div className="nxs-detail-account"><span>Créditos disponibles</span><strong>{state.data.creditsLeft.toLocaleString('es-ES')}</strong></div>}
      {voices.data && <div className="nxs-detail-account"><span>Voces disponibles</span><strong>{voices.data.length}</strong></div>}
      <h3>Qué podrá hacer Uony</h3>
      <ul>
        <li>Leer tus guiones con la voz que elijas.</li>
        <li>Clonar una voz a partir de un audio, si tienes sus derechos.</li>
        <li>Usar la misma voz para un personaje en todos sus vídeos.</li>
      </ul>
      {own ? <div className="nxs-detail-actions">
        {confirm && <p role="status">¿Dejar de usar tu cuenta? Estudio volverá a la cuenta incluida en Uonify. Tus voces clonadas en tu cuenta dejarán de estar disponibles aquí.</p>}
        <button className="nxs-text-button" disabled={busy} onClick={() => confirm ? disconnect.mutate() : setConfirm(true)}>{disconnect.isPending ? 'Desconectando…' : confirm ? 'Confirmar' : 'Usar la cuenta de Uonify'}</button>
        {confirm && <button className="nxs-text-button" disabled={busy} onClick={() => setConfirm(false)}>Mantener mi cuenta</button>}
      </div> : <form className="nxs-detail-actions nxs-key-form" onSubmit={event => { event.preventDefault(); if (key.trim()) connect.mutate(); }}>
        <h3>Usar tu propia cuenta de ElevenLabs</h3>
        <p>Pega una clave de API de tu cuenta (ElevenLabs › MCP y API › Claves de API). La guardamos cifrada y no se vuelve a mostrar. Necesita permiso para Texto a voz, Voces y Música.</p>
        <label className="nxs-field"><span>Clave de API</span>
          <input type="password" autoComplete="off" spellCheck={false} value={key} onChange={event => setKey(event.target.value)} placeholder="sk_…" aria-describedby="nxs-key-help" />
        </label>
        <small id="nxs-key-help">Puedes quitarla cuando quieras; Estudio seguirá funcionando con la cuenta de Uonify.</small>
        <button type="submit" className="nxs-primary" disabled={busy || !key.trim()}>{connect.isPending ? 'Comprobando la clave…' : 'Conectar mi cuenta'}</button>
      </form>}
    </>}
    {(connect.isError || disconnect.isError) && <p role="alert">{errorMessage(connect.error ?? disconnect.error)}</p>}
    {connect.isSuccess && <p role="status">Tu cuenta de ElevenLabs ya está conectada.</p>}
  </section>;
}
