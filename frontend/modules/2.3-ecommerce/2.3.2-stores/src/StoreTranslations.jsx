import React, { useState } from 'react';
import { ecommerceMessages } from '../../src/message-catalogs.mjs';
import { storeLanguageOptions, resolveLocalization, samePlaceholders } from '../../../../shared/i18n/locales.mjs';
import { exportTranslationBatch, importTranslationBatch } from '../../../../shared/i18n/translation-batch.mjs';

export default function StoreTranslations({ configuration = {}, domain, onDirty = () => {} }) {
  const initial = configuration.localization?.messages || {};
  const languages = storeLanguageOptions(configuration);
  const [messages, setMessages] = useState(initial);
  const [sourceLocale, setSourceLocale] = useState(() => resolveLocalization(configuration, undefined, domain === 'salascorreia.pt' ? 'pt-PT' : 'es-ES').baseLocale);
  const [targetLocale, setTargetLocale] = useState(sourceLocale === 'pt-PT' ? 'es-ES' : 'pt-PT');
  const [query, setQuery] = useState('');
  const [page, setPage] = useState(0);
  const [pendingOnly, setPendingOnly] = useState(false);
  const [error, setError] = useState('');
  const source = { ...ecommerceMessages[sourceLocale], ...messages[sourceLocale] };
  const target = { ...ecommerceMessages[targetLocale], ...messages[targetLocale] };
  const ids = Object.keys(source).filter(id => (!pendingOnly || !target[id]?.trim())
    && `${source[id]} ${target[id] || ''}`.toLocaleLowerCase().includes(query.toLocaleLowerCase()));
  const selected = ids.slice(page * 20, (page + 1) * 20);
  const selectLanguage = setter => event => { setter(event.target.value); setPage(0); setError(''); };
  const update = (id, text) => {
    onDirty();
    setError('');
    setMessages(current => {
      const entries = { ...current[targetLocale] };
      if (text.trim() && text !== ecommerceMessages[targetLocale]?.[id]) entries[id] = text; else delete entries[id];
      return { ...current, [targetLocale]: entries };
    });
  };
  const download = () => {
    const batch = exportTranslationBatch(ecommerceMessages, sourceLocale, targetLocale, messages);
    const url = URL.createObjectURL(new Blob([JSON.stringify(batch, null, 2)], { type: 'application/json' }));
    const anchor = document.createElement('a'); anchor.href = url;
    anchor.download = `storefront-${sourceLocale}-${targetLocale}.json`; anchor.click();
    setTimeout(() => URL.revokeObjectURL(url), 0);
  };
  const upload = async event => {
    const file = event.target.files?.[0]; event.target.value = '';
    if (!file) return;
    try {
      if (file.size > 512 * 1024) throw new Error('El lote debe ocupar menos de 512 KB.');
      const batch = JSON.parse(await file.text());
      setMessages(importTranslationBatch(ecommerceMessages, batch, sourceLocale, targetLocale, messages));
      onDirty();
      setError('');
    } catch (reason) { setError(reason.message || 'No se pudo leer el lote.'); }
  };
  return <>
    <input type="hidden" name="translationMessages" value={JSON.stringify(messages)} />
    <div className="payment-fields">
      <label>Idioma original<select value={sourceLocale} onChange={selectLanguage(setSourceLocale)}>{languages.map(item => <option key={item.code} value={item.code}>{item.name}</option>)}</select></label>
      <label>Traducir a<select value={targetLocale} onChange={selectLanguage(setTargetLocale)}>{languages.map(item => <option key={item.code} value={item.code}>{item.name}</option>)}</select></label>
      <label>Buscar texto<input value={query} onChange={event => { setQuery(event.target.value); setPage(0); }} /></label>
      <label><input type="checkbox" checked={pendingOnly} onChange={event => { setPendingOnly(event.target.checked); setPage(0); }} /> Solo pendientes</label>
    </div>
    <p>Textos de la interfaz de compra. Los productos y categorías conservan su contenido original. Guardar traducciones publica las modificaciones de esta tienda.</p>
    <div className="payment-form-actions"><button type="button" className="ops-button secondary" onClick={download}>Exportar lote JSON</button><label>Importar lote JSON<input type="file" accept="application/json,.json" onChange={upload} /></label><button type="button" className="ops-button secondary" onClick={() => { setMessages(initial); onDirty(); }}>Descartar traducciones sin guardar</button></div>
    <p>La importación completa campos sin personalizar y conserva los textos personalizados existentes.</p>
    {error && <p role="alert" className="notice error">{error}</p>}
    {selected.map(id => <label key={`${targetLocale}:${id}`} className="translation-row">
      <span className="translation-source">{source[id]}</span>
      <textarea aria-label={`Traducción: ${source[id]}`} value={target[id] || ''} maxLength={4000} rows={2} onChange={event => {
        event.target.setCustomValidity(event.target.value && !samePlaceholders(source[id], event.target.value) ? 'Conserva las variables entre llaves.' : '');
        update(id, event.target.value);
      }} />
    </label>)}
    <div className="payment-form-actions"><button type="button" className="ops-button secondary" disabled={page === 0} onClick={() => setPage(value => value - 1)}>Anterior</button><span>{ids.length} textos · {ids.length ? page * 20 + 1 : 0}–{Math.min((page + 1) * 20, ids.length)}</span><button type="button" className="ops-button secondary" disabled={(page + 1) * 20 >= ids.length} onClick={() => setPage(value => value + 1)}>Siguiente</button></div>
  </>;
}
