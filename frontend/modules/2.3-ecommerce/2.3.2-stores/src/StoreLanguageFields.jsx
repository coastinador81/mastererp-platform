import React from 'react';
import { storeLanguageOptions, resolveLocalization } from '../../../../shared/i18n/locales.mjs';

export function StoreLanguageFields({ configuration, domain }) {
  const legacy = domain === 'salascorreia.pt' ? 'pt-PT' : 'es-ES';
  const { baseLocale, enabledLocales } = resolveLocalization(configuration, undefined, legacy);
  const languages = storeLanguageOptions({ localization: { baseLocale, enabledLocales } });
  return <div className="payment-fields">
    <label>Idioma base de la tienda
      <select name="baseLocale" defaultValue={baseLocale} required>
        {languages.map(locale => <option key={locale.code} value={locale.code}>{locale.name}</option>)}
      </select>
      <small>Idioma original del contenido. Es independiente del país y de la moneda.</small>
    </label>
    <div><span>Otros idiomas de la tienda</span>
      {languages.map(locale => <label key={locale.code}>
        <input type="checkbox" name="enabledLocales" value={locale.code} defaultChecked={enabledLocales.includes(locale.code)} /> {locale.name}
      </label>)}
      <small>El idioma base siempre permanece habilitado.</small>
    </div>
  </div>;
}

export function storeLanguagesFromForm(form) {
  const baseLocale = String(form.get('baseLocale') || 'es-ES');
  const messages = JSON.parse(String(form.get('translationMessages') || '{}'));
  return { baseLocale, enabledLocales: [...new Set([baseLocale, ...form.getAll('enabledLocales').map(String)])], messages };
}
