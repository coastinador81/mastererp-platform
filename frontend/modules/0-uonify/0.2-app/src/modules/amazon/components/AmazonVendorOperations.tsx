import { useId, useState } from 'react';
import { errorMessage } from '@/shared/api/client';
import { amazonVendorApi, type VendorMarket, type VendorOrder, type VendorReport, type VendorReportType, type VendorShipment } from '../api/amazonVendorApi';
import '../styles/amazon-vendor-listing.css';

type Tab = 'orders' | 'shipments' | 'reports';
const MARKETS: { id: VendorMarket; label: string }[] = [
  { id: 'ES', label: 'España' }, { id: 'DE', label: 'Alemania' }, { id: 'FR', label: 'Francia' }, { id: 'IT', label: 'Italia' },
];
const REPORTS: { id: VendorReportType; label: string }[] = [
  { id: 'GET_VENDOR_SALES_REPORT', label: 'Ventas' },
  { id: 'GET_VENDOR_TRAFFIC_REPORT', label: 'Tráfico' },
  { id: 'GET_VENDOR_INVENTORY_REPORT', label: 'Inventario' },
  { id: 'GET_VENDOR_FORECASTING_REPORT', label: 'Previsión' },
  { id: 'GET_VENDOR_NET_PURE_PRODUCT_MARGIN_REPORT', label: 'Margen (Net PPM)' },
];
const STATUS: Record<string, string> = { IN_QUEUE: 'En cola en Amazon', IN_PROGRESS: 'Amazon lo está preparando', DONE: 'Listo', CANCELLED: 'Amazon no tiene datos para ese periodo', FATAL: 'Amazon no ha podido generarlo' };

const iso = (date: Date) => date.toISOString().slice(0, 10);
function lastWeek() { const end = new Date(); const start = new Date(end.getTime() - 7 * 86_400_000); return { start: iso(start), end: iso(end) }; }
const amount = (value: { amount: number | string | null; unit: string | null } | null) => value ? `${value.amount ?? ''} ${value.unit ?? ''}`.trim() : '';
const cell = (value: unknown) => value === null || value === undefined ? '' : typeof value === 'object' ? JSON.stringify(value) : String(value);

/** Pedidos de compra, envíos e informes de Retail Analytics de Amazon Vendor. Solo lectura. */
export function AmazonVendorOperations() {
  const [tab, setTab] = useState<Tab>('orders');
  const [market, setMarket] = useState<VendorMarket>('ES');
  const [vendorCode, setVendorCode] = useState('');
  const [{ start, end }, setRange] = useState(lastWeek);
  const [reportType, setReportType] = useState<VendorReportType>('GET_VENDOR_SALES_REPORT');
  const [orders, setOrders] = useState<VendorOrder[] | null>(null);
  const [shipments, setShipments] = useState<VendorShipment[] | null>(null);
  const [report, setReport] = useState<VendorReport | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const ids = useId();
  const codeOk = /^[A-Z0-9]{5}$/.test(vendorCode);

  const run = async (work: () => Promise<void>) => {
    if (busy) return;
    setBusy(true); setMessage('');
    try { await work(); } catch (error) { setMessage(errorMessage(error)); } finally { setBusy(false); }
  };
  const load = () => run(async () => {
    if (tab === 'orders') setOrders((await amazonVendorApi.purchaseOrders(vendorCode, start, end)).orders);
    else if (tab === 'shipments') setShipments((await amazonVendorApi.shipments(start, end)).shipments);
    else {
      setReport(null);
      const { reportId } = await amazonVendorApi.createReport(market, reportType, start, end);
      setReport(await amazonVendorApi.report(reportId));
    }
  });
  const refresh = () => report && run(async () => setReport(await amazonVendorApi.report(report.reportId)));
  const tabs: { id: Tab; label: string }[] = [{ id: 'orders', label: 'Pedidos de compra' }, { id: 'shipments', label: 'Envíos' }, { id: 'reports', label: 'Informes' }];

  return <section className="amz-listing" aria-labelledby={`${ids}-title`}>
    <h3 id={`${ids}-title`}>Tus datos de proveedor</h3>
    <p>Pedidos, envíos e informes de tu cuenta de Amazon Vendor. Solo lectura: Uonify no confirma ni cambia nada.</p>
    <div className="amz-ops-tabs" role="tablist" aria-label="Datos de proveedor">
      {tabs.map(t => <button key={t.id} role="tab" aria-selected={tab === t.id} className="nxs-text-button" onClick={() => { setTab(t.id); setMessage(''); }}>{t.label}</button>)}
    </div>
    <div className="amz-listing-grid">
      {tab !== 'shipments' && <label>Tienda<select value={market} onChange={e => setMarket(e.target.value as VendorMarket)}>
        {MARKETS.map(m => <option key={m.id} value={m.id}>{m.label}</option>)}</select></label>}
      {tab === 'orders' && <label>Código de proveedor<input value={vendorCode} maxLength={5} placeholder="Ej.: 1Z9NZ" autoComplete="off"
        onChange={e => setVendorCode(e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, ''))} /></label>}
      {tab === 'reports' && <label>Informe<select value={reportType} onChange={e => setReportType(e.target.value as VendorReportType)}>
        {REPORTS.map(r => <option key={r.id} value={r.id}>{r.label}</option>)}</select></label>}
      <label>Desde<input type="date" value={start} onChange={e => setRange({ start: e.target.value, end })} /></label>
      <label>Hasta<input type="date" value={end} onChange={e => setRange({ start, end: e.target.value })} /></label>
    </div>
    <div className="nxs-detail-actions">
      <button className="nxs-primary" disabled={busy || (tab === 'orders' && !codeOk)} onClick={() => void load()}>
        {busy ? 'Consultando Amazon…' : tab === 'reports' ? 'Pedir informe a Amazon' : 'Consultar en Amazon'}</button>
    </div>
    {message && <p role="alert">{message}</p>}
    {tab === 'orders' && orders && (orders.length ? <table className="amz-ops-table"><thead><tr><th>Pedido</th><th>Fecha</th><th>Estado</th><th>Destino</th><th>Artículos</th></tr></thead>
      <tbody>{orders.map(o => <tr key={o.purchaseOrderNumber}><td>{o.purchaseOrderNumber}</td><td>{o.date?.slice(0, 10)}</td><td>{o.state}</td><td>{o.shipTo}</td>
        <td>{o.items.map(i => `${i.asin} × ${amount(i.quantity)}${i.netCost ? ` (${amount(i.netCost)})` : ''}`).join(' · ')}</td></tr>)}</tbody></table>
      : <p role="status">Amazon no tiene pedidos de compra para ese código y esas fechas.</p>)}
    {tab === 'shipments' && shipments && (shipments.length ? <table className="amz-ops-table"><thead><tr><th>Envío</th><th>Creado</th><th>Estado</th><th>Destino</th><th>Pedidos</th></tr></thead>
      <tbody>{shipments.map(s => <tr key={s.shipmentId}><td>{s.shipmentId}</td><td>{s.created?.slice(0, 10)}</td><td>{s.status}</td><td>{s.shipTo}</td><td>{s.purchaseOrders.join(', ')}</td></tr>)}</tbody></table>
      : <p role="status">Amazon no tiene envíos para esas fechas.</p>)}
    {tab === 'reports' && report && <div className="amz-listing-result" role="status">
      <strong>{STATUS[report.status] ?? report.status}</strong>
      {report.status !== 'DONE' && report.status !== 'CANCELLED' && report.status !== 'FATAL' && <p><button className="nxs-text-button" disabled={busy} onClick={() => void refresh()}>Comprobar de nuevo</button></p>}
      {report.document && Object.entries(report.document.tables).map(([name, table]) => <div key={name}>
        <p>{name}: {table.total} filas{table.total > table.rows.length ? ` (se muestran ${table.rows.length})` : ''}</p>
        {table.rows.length > 0 && <div className="amz-ops-scroll"><table className="amz-ops-table"><thead><tr>{Object.keys(table.rows[0]).map(k => <th key={k}>{k}</th>)}</tr></thead>
          <tbody>{table.rows.slice(0, 50).map((row, i) => <tr key={i}>{Object.keys(table.rows[0]).map(k => <td key={k}>{cell(row[k])}</td>)}</tr>)}</tbody></table></div>}
      </div>)}
    </div>}
  </section>;
}
