import React, { useEffect, useRef, useState } from 'react';
import LoadingState from '../../../../shared/loading-state/LoadingState.jsx';
import Toast from '../../../../shared/toast/Toast.jsx';
import { StoreLanguageFields, storeLanguagesFromForm } from './StoreLanguageFields.jsx';
import StoreTranslations from './StoreTranslations.jsx';
import './payment-configuration.css';
import './store-translations.css';

export default function TranslationConfiguration({ runtime }) {
  const [store, setStore] = useState(null);
  const [state, setState] = useState('loading');
  const [revision, setRevision] = useState(0);
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const lock = useRef(false), alive = useRef(false);
  const writable = runtime.permissions.includes('digital_sales.ecommerce.write');
  const { api, tenant, company, request, store: storeId } = runtime;
  const base = `${api}/v1/companies/${company}/stores`;
  useEffect(() => {
    alive.current = true;
    const controller = new AbortController();
    request(base, { headers: { 'X-Tenant-Id': tenant }, signal: controller.signal }).then(data => {
      if (controller.signal.aborted) return;
      if (!Array.isArray(data.items)) throw new Error('Invalid stores');
      setStore(data.items.find(item => item.id === storeId) || null);
      setState('ready');
    }).catch(() => { if (!controller.signal.aborted) setState('error'); });
    return () => { alive.current = false; controller.abort(); };
  }, [base, tenant, request, storeId, revision]);
  useEffect(() => {
    const warn = event => { if (dirty) { event.preventDefault(); event.returnValue = ''; } };
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, [dirty]);
  async function changeStore(id) {
    if (dirty && !window.confirm('¿Descartar los cambios sin guardar?')) return;
    setError('');
    try { await runtime.selectStore(id); setDirty(false); }
    catch { setError('No pudimos cambiar la tienda seleccionada.'); }
  }
  async function save(event) {
    event.preventDefault();
    if (!store || !writable || lock.current) return;
    const localization = storeLanguagesFromForm(new FormData(event.currentTarget));
    lock.current = true; setSaving(true); setError(''); setMessage('');
    try {
      const saved = await request(`${base}/${store.id}`, {
        method: 'PATCH', headers: { 'X-Tenant-Id': tenant, 'Content-Type': 'application/json' },
        body: JSON.stringify({ version: store.version, changes: { configuration: { ...store.configuration, localization } } }),
      });
      if (!saved?.id || !saved.version) throw new Error('Invalid store');
      if (alive.current) { setStore(saved); setDirty(false); setMessage('Idiomas y traducciones guardados.'); }
      void runtime.refresh(true).catch(() => { if (alive.current) setError('Los textos se guardaron, pero no se pudo actualizar el contexto. Pulsa Actualizar.'); });
    } catch (reason) {
      if (alive.current) setError(reason?.status === 409
        ? 'La tienda cambió. Actualiza antes de volver a guardar.'
        : 'No se pudieron guardar las traducciones. Revisa los textos, las variables y tus permisos.');
    } finally { lock.current = false; if (alive.current) setSaving(false); }
  }
  return <section className="canonical-module store-translations-module">
    <div className="page-heading"><div><nav className="supplier-breadcrumb"><span>E-commerce</span><span>/</span><span>Tiendas</span></nav><h1>Traducciones</h1><p className="supplier-subtitle">Gestiona los idiomas y textos de la tienda seleccionada.</p></div>
      <button type="button" className="ops-button secondary" disabled={saving} onClick={() => {
        if (dirty && !window.confirm('¿Descartar los cambios sin guardar?')) return;
        setDirty(false); setState('loading'); setError(''); setRevision(value => value + 1);
      }}>Actualizar</button></div>
    <label className="translations-store-selector">Tienda<select value={storeId} disabled={saving} onChange={event => void changeStore(event.target.value)}>
      {runtime.stores.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
    </select></label>
    {state === 'loading' ? <LoadingState /> : state === 'error' ? <p role="alert">No pudimos consultar la tienda. Pulsa Actualizar para reintentar.</p> : !store ? <p>No hay una tienda seleccionada.</p> :
      <form key={`${store.id}:${store.version}:${revision}`} className="payment-config-detail" onSubmit={save} onChange={() => setDirty(true)}>
        <fieldset disabled={!writable || saving}><legend>Idiomas de {store.name}</legend><StoreLanguageFields configuration={store.configuration} domain={store.domain} /></fieldset>
        <fieldset disabled={!writable || saving}><legend>Textos del Storefront</legend><StoreTranslations configuration={store.configuration} domain={store.domain} onDirty={() => setDirty(true)} /></fieldset>
        <div className="payment-form-actions"><button className="ops-button" disabled={!writable || saving || !dirty}>{saving ? 'Guardando…' : 'Guardar traducciones'}</button>
          <button type="button" className="ops-button secondary" disabled={saving || !dirty} onClick={() => { setDirty(false); setRevision(value => value + 1); }}>Descartar cambios</button></div>
      </form>}
    {error && <p className="notice error" role="alert">{error}</p>}
    {message && <Toast message={message} tone="success" onClose={() => setMessage('')} />}
  </section>;
}
