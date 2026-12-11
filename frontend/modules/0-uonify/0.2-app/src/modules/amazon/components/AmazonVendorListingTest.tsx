import { useId, useState } from 'react';
import { errorMessage } from '@/shared/api/client';
import { amazonVendorApi, type VendorListingResult, type VendorMarket, type VendorProductType, type VendorRequirements } from '../api/amazonVendorApi';
import '../styles/amazon-vendor-listing.css';

const MARKETS: { id: VendorMarket; label: string; marketplace: string; language: string }[] = [
  { id: 'ES', label: 'España', marketplace: 'A1RKKUPIHCS9HS', language: 'es_ES' },
  { id: 'DE', label: 'Alemania', marketplace: 'A1PA6795UKMFR9', language: 'de_DE' },
  { id: 'FR', label: 'Francia', marketplace: 'A13V1IB3VIYZZH', language: 'fr_FR' },
  { id: 'IT', label: 'Italia', marketplace: 'APJ6JRA9NG5V4', language: 'it_IT' },
];

/** Ficha mínima de ejemplo: Amazon dirá qué falta. */
export function exampleAttributes(market: VendorMarket): string {
  const { marketplace, language } = MARKETS.find(m => m.id === market) ?? MARKETS[0];
  return JSON.stringify({
    item_name: [{ value: 'Make It Possible by Uonify', language_tag: language, marketplace_id: marketplace }],
    brand: [{ value: 'Uonify', language_tag: language, marketplace_id: marketplace }],
  }, null, 2);
}

function parseAttributes(text: string): Record<string, unknown[]> | null {
  try {
    const value: unknown = JSON.parse(text);
    if (!value || typeof value !== 'object' || Array.isArray(value)) return null;
    return Object.values(value).every(Array.isArray) ? value as Record<string, unknown[]> : null;
  } catch { return null; }
}

const STATUS: Record<VendorListingResult['status'], string> = {
  VALID: 'Amazon acepta la ficha. No se ha publicado nada.',
  INVALID: 'Amazon ha encontrado problemas en la ficha. No se ha publicado nada.',
  ACCEPTED: 'Amazon ha recibido la ficha para publicarla.',
};

/** Prueba de alta de producto como proveedor: Amazon valida la ficha y no crea nada. */
export function AmazonVendorListingTest() {
  const [market, setMarket] = useState<VendorMarket>('ES');
  const [vendorCode, setVendorCode] = useState('');
  const [sku, setSku] = useState('UON-PRUEBA-01');
  const [productType, setProductType] = useState('');
  const [keywords, setKeywords] = useState('');
  const [attributes, setAttributes] = useState(() => exampleAttributes('ES'));
  const [types, setTypes] = useState<VendorProductType[] | null>(null);
  const [required, setRequired] = useState<VendorRequirements | null>(null);
  const [result, setResult] = useState<VendorListingResult | null>(null);
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState('');
  const ids = useId();
  const codeOk = /^[A-Z0-9]{5}$/.test(vendorCode);
  const typeOk = /^[A-Z0-9_]{1,100}$/.test(productType);

  const run = async (kind: string, work: () => Promise<void>) => {
    if (busy) return;
    setBusy(kind); setMessage('');
    try { await work(); } catch (error) { setMessage(errorMessage(error)); } finally { setBusy(''); }
  };
  const search = () => run('search', async () => {
    setTypes((await amazonVendorApi.productTypes(market, keywords.trim())).productTypes);
  });
  const loadRequired = () => run('required', async () => {
    setRequired(await amazonVendorApi.requirements(market, vendorCode, productType));
  });
  const validate = () => run('validate', async () => {
    const parsed = parseAttributes(attributes);
    if (!parsed) { setMessage('Los atributos deben ser un objeto JSON cuyos valores sean listas.'); return; }
    setResult(null);
    setResult(await amazonVendorApi.validate({ market, vendorCode, sku: sku.trim(), productType, attributes: parsed }));
  });
  const changeMarket = (value: VendorMarket) => {
    setMarket(value); setTypes(null); setRequired(null); setResult(null);
    setAttributes(exampleAttributes(value));
  };

  return <section className="amz-listing" aria-labelledby={`${ids}-title`}>
    <h3 id={`${ids}-title`}>Probar una ficha de producto</h3>
    <p>Amazon revisa la ficha y dice qué falta o qué está mal. Es solo una prueba: no se publica nada.</p>
    <div className="amz-listing-grid">
      <label>Tienda<select value={market} onChange={e => changeMarket(e.target.value as VendorMarket)}>
        {MARKETS.map(m => <option key={m.id} value={m.id}>{m.label}</option>)}
      </select></label>
      <label>Código de proveedor<input value={vendorCode} maxLength={5} placeholder="Ej.: 1Z9NZ" autoComplete="off"
        onChange={e => setVendorCode(e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, ''))} /></label>
      <label>SKU<input value={sku} maxLength={40} autoComplete="off" onChange={e => setSku(e.target.value)} /></label>
      <label>Tipo de producto<input value={productType} maxLength={100} placeholder="Ej.: WATCH" autoComplete="off"
        onChange={e => { setProductType(e.target.value.toUpperCase().replace(/[^A-Z0-9_]/g, '')); setRequired(null); }} /></label>
    </div>
    <div className="amz-listing-row">
      <label className="amz-listing-grow">Buscar tipo de producto<input value={keywords} maxLength={80} placeholder="Ej.: reloj" onChange={e => setKeywords(e.target.value)} /></label>
      <button className="nxs-text-button" disabled={!!busy || keywords.trim().length < 2} onClick={() => void search()}>{busy === 'search' ? 'Buscando…' : 'Buscar'}</button>
    </div>
    {types && (types.length ? <ul className="amz-listing-types" aria-label="Tipos de producto">
      {types.map(t => <li key={t.name}><button className="nxs-text-button" onClick={() => { setProductType(t.name); setRequired(null); }}>{t.displayName} <span>({t.name})</span></button></li>)}
    </ul> : <p>Amazon no ha encontrado tipos de producto con esa búsqueda.</p>)}
    <button className="nxs-text-button" disabled={!!busy || !codeOk || !typeOk} onClick={() => void loadRequired()}>{busy === 'required' ? 'Consultando…' : 'Ver campos obligatorios'}</button>
    {required && <div className="amz-listing-required"><strong>Campos obligatorios de {required.productType} ({required.required.length})</strong>
      <p>{required.required.map(r => `${r.title} (${r.name})`).join(' · ')}</p></div>}
    <label className="amz-listing-attributes">Atributos de la ficha (JSON)
      <textarea value={attributes} rows={10} spellCheck={false} onChange={e => setAttributes(e.target.value)} /></label>
    <div className="nxs-detail-actions">
      <button className="nxs-primary" disabled={!!busy || !codeOk || !typeOk || !sku.trim()} onClick={() => void validate()}>{busy === 'validate' ? 'Validando con Amazon…' : 'Validar con Amazon (sin publicar)'}</button>
    </div>
    {message && <p role="alert">{message}</p>}
    {result && <div className={`amz-listing-result amz-listing-${result.status.toLowerCase()}`} role="status">
      <strong>{result.status === 'VALID' ? 'Ficha válida' : result.status === 'INVALID' ? 'Ficha con problemas' : 'Ficha recibida'}</strong>
      <p>{STATUS[result.status]}</p>
      {result.issues.length > 0 && <ul aria-label="Respuesta de Amazon">{result.issues.map((issue, index) => <li key={index}>
        <span className="amz-listing-severity">{issue.severity === 'ERROR' ? 'Error' : issue.severity === 'WARNING' ? 'Aviso' : issue.severity || 'Nota'}</span>
        {issue.message}{issue.attributeNames.length > 0 && <em> · {issue.attributeNames.join(', ')}</em>}<small> ({issue.code})</small>
      </li>)}</ul>}
      {result.requestId && <small>Referencia de Amazon: {result.requestId}</small>}
    </div>}
  </section>;
}
