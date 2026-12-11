import { useId, useState } from 'react';
import { errorMessage } from '@/shared/api/client';
import { amazonVendorApi, type VendorFeedRow, type VendorFeed } from '../api/amazonVendorApi';

/** Una línea por producto: EAN;SKU;stock;precio;título (el título es opcional). Separa por «;» o tabulador; si no hay, por «,». */
export function parseFeedRows(text: string): VendorFeedRow[] {
  return text.split(/\r?\n/).map(line => line.trim()).filter(Boolean)
    .filter(line => !/^ean\b/i.test(line))
    .map(line => {
      const [ean = '', sku = '', qty = '', price = '', ...title] = line.split(/[;\t]/.test(line) ? /[;\t]/ : ',').map(part => part.trim());
      return { ean, sku, qty_on_hand: Number.parseInt(qty, 10), price, title: title.join(' ') };
    });
}

function download(feed: VendorFeed) {
  const url = URL.createObjectURL(new Blob([feed.content], { type: 'text/plain' }));
  const link = document.createElement('a');
  link.href = url; link.download = feed.fileName;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** Stock y precios por EDI dentro de la conexión Amazon Vendor. Prepara el fichero; no lo envía. */
export function AmazonVendorEdi() {
  const [vendorCode, setVendorCode] = useState('');
  const [text, setText] = useState('');
  const [feed, setFeed] = useState<VendorFeed | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const ids = useId();
  const rows = parseFeedRows(text);
  const ready = /^[A-Z0-9]{5}$/.test(vendorCode) && rows.length > 0;

  const prepare = async () => {
    if (busy) return;
    setBusy(true); setMessage(''); setFeed(null);
    try { setFeed(await amazonVendorApi.retailFeed(vendorCode, rows)); } catch (error) { setMessage(errorMessage(error)); } finally { setBusy(false); }
  };

  return <div aria-labelledby={`${ids}-edi`}>
    <p id={`${ids}-edi`}>Prepara el fichero de stock y precios que Amazon recibe por EDI. Ahora solo se prepara para revisarlo y descargarlo: no se envía nada a Amazon.</p>
    <div className="amz-listing-grid">
      <label>Código de proveedor<input value={vendorCode} maxLength={5} placeholder="Ej.: 1Z9NZ" autoComplete="off"
        onChange={e => setVendorCode(e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, ''))} /></label>
    </div>
    <label>Productos (una línea por producto: EAN;SKU;stock;precio;título)
      <textarea rows={6} value={text} placeholder="8400000000017;UON-KIT-01;12;34,90;Make It Possible" onChange={e => setText(e.target.value)} /></label>
    <div className="nxs-detail-actions">
      <button className="nxs-primary" disabled={busy || !ready} onClick={() => void prepare()}>{busy ? 'Preparando…' : 'Preparar fichero'}</button>
    </div>
    {message && <p role="alert">{message}</p>}
    {feed && <div className="amz-listing-result" role="status">
      <strong>{feed.fileName}: {feed.rows} productos. No se ha enviado a Amazon.</strong>
      <pre className="amz-ops-scroll">{feed.content.split('\n').slice(0, 11).join('\n')}</pre>
      <p><button className="nxs-text-button" onClick={() => download(feed)}>Descargar fichero</button></p>
    </div>}
  </div>;
}
