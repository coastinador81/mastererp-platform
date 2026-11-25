import React, { useCallback, useEffect, useState } from "react";
import "./style.css";
import { detailFromHash, readableStatus } from "../../../2.3-ecommerce/src/operationView.mjs";
import FinanceIcon from "../../../2.2-finance/src/FinanceIcon.jsx";
import StatusBadge from "../../../../shared/status-badge/StatusBadge.jsx";
import LoadingState from "../../../../shared/loading-state/LoadingState.jsx";
import { localDateKey, operationalOrdersByNode } from "./nodeUsage.mjs";
import Toast from "../../../../shared/toast/Toast.jsx";
import {collectCursorPages,collectOffsetPages} from "../../../2.3-ecommerce/src/operationPages.mjs";
const call = (r, p, o = {}) =>
  r.request(r.api + p, {
    ...o,
    headers: {
      "X-Tenant-Id": r.tenant,
      "Content-Type": "application/json",
      ...(o.headers || {}),
    },
  });
export default function Nodes({ runtime }) {
  const [items, setItems] = useState([]),
    [selected, setSelected] = useState(null),
    [usage, setUsage] = useState({}),
    [loading, setLoading] = useState(true),
    [error, setError] = useState(""),
    [notice,setNotice]=useState(""),
    write = runtime.permissions.includes("operations.nodes.write");
  const load = useCallback(async () => {
    setLoading(true);
    try {
      const rows = (await call(runtime, `/v1/companies/${runtime.company}/nodes`)).items;
      const canReadOrders=runtime.permissions.includes("operations.orders.read"),canReadPreparation=runtime.permissions.includes("operations.preparation.read"),canReadRoutes=runtime.permissions.includes("operations.routes.read");
      const [orders,preparations,routes]=await Promise.all([canReadOrders?collectCursorPages((cursor,limit)=>call(runtime,`/v1/companies/${runtime.company}/orders?limit=${limit}${cursor?`&cursor=${encodeURIComponent(cursor)}`:""}`)):[],canReadPreparation?collectOffsetPages((offset,limit)=>call(runtime,`/v1/companies/${runtime.company}/preparations?limit=${limit}&offset=${offset}`)):[],canReadRoutes?collectOffsetPages((offset,limit)=>call(runtime,`/v1/companies/${runtime.company}/routes?limit=${limit}&offset=${offset}`)):[]]);
      setUsage(operationalOrdersByNode({orders,preparations,routes,today:localDateKey()}));
      const requested = detailFromHash("nodes");
      setItems(rows);
      setSelected((current) => rows.find((x) => x.id === (requested || current?.id)) || rows[0] || null);
      setError("");
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }, [runtime]);
  useEffect(() => {
    if (runtime.company) load();
  }, [runtime.company]);
  async function save(e) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    try {
      await call(
        runtime,
        `/v1/companies/${runtime.company}/nodes/${selected.id}`,
        {
          method: "PUT",
          body: JSON.stringify({
            version: selected.version,
            accepts_orders: f.get("accepts") === "on",
            coverage_radius_km: Number(f.get("radius")),
            daily_capacity: Number(f.get("capacity")),
            minimum_order: Number(f.get("minimum")),
            delivery_fee: Number(f.get("fee")),
            location: {
              ...(selected.location || {}),
              address: String(f.get("address") || "").trim(),
              latitude: Number(f.get("latitude")),
              longitude: Number(f.get("longitude")),
            },
          }),
        },
      );
      await load();
      setNotice("Nodo actualizado correctamente.");
    } catch (x) {
      setError(x.message);
    }
  }
  return (
    <section className={`canonical-module nodes-module operation-directory ${selected ? "detail-open" : "list-open"}`}>
      <Toast message={error} tone="error" onClose={()=>setError("")}/>
      <Toast message={!error&&notice} tone="success" onClose={()=>setNotice("")}/>
      <div className="page-heading">
        <div>
          <nav className="supplier-breadcrumb"><span>E-commerce</span><span>/</span><span className="current">Operaciones</span></nav>
          <h1>Nodos</h1>
          <p className="supplier-subtitle">Configura las ubicaciones que atienden tus pedidos.</p>
        </div>
        <button disabled={loading} onClick={load}>{loading ? "Actualizando…" : "Actualizar"}</button>
      </div>
      <div className="operation-master-detail">
        <div className="panel operation-list">
          <header><div><h2>Ubicaciones operativas</h2><p>{items.length} nodos activos</p></div></header>
          {items.map((n) => (
            <button type="button" className={`operation-list-item ${selected?.id===n.id?'selected':''}`}
              key={n.id}
              onClick={()=>setSelected(n)}
            >
              <span className="ops-row-icon"><FinanceIcon name="location"/></span>
              <span>
                <strong>{n.name}</strong>
                <small>{n.code}</small>
              </span>
              <span className="row-action"><StatusBadge status={n.status}>{readableStatus(n.status)}</StatusBadge><small>{usage[n.id]??0} pedidos operados hoy</small><i>›</i></span>
            </button>
          ))}
          {loading ? <LoadingState label="Cargando nodos…"/> : !items.length && <p>No hay nodos configurados.</p>}
        </div>
        <aside className="panel operation-detail">
          {selected ? (
            write ? (
              <form key={`${selected.id}:${selected.version}`} onSubmit={save}>
                <div className="node-form-heading"><div><small>UBICACIÓN OPERATIVA</small><h2>{selected.name}</h2></div><StatusBadge status={selected.status}>{readableStatus(selected.status)}</StatusBadge></div>
                <div className="node-capacity"><span className="ops-metric-icon"><FinanceIcon name="summary"/></span><span className="node-capacity-copy"><small>Capacidad operada hoy</small><strong>{usage[selected.id]??0} de {selected.daily_capacity} pedidos</strong><i><span style={{width:`${selected.daily_capacity?Math.min(100,Math.round((usage[selected.id]||0)/selected.daily_capacity*100)):0}%`}}/></i></span><b>{selected.daily_capacity?Math.min(100,Math.round((usage[selected.id]||0)/selected.daily_capacity*100)):0}%</b></div>
                <label className="ops-switch-row"><span><strong>Acepta pedidos</strong><small>Permite asignar nuevos pedidos a esta ubicación.</small></span><span className="ops-switch"><input name="accepts" type="checkbox" defaultChecked={selected.accepts_orders}/><i/></span></label>
                <label>
                  Cobertura de entrega (km)
                  <input
                    name="radius"
                    type="number"
                    min="0"
                    step=".01"
                    defaultValue={selected.coverage_radius_km}
                  />
                </label>
                <label>
                  Capacidad diaria
                  <input
                    name="capacity"
                    type="number"
                    min="0"
                    defaultValue={selected.daily_capacity}
                  />
                </label>
                <label>
                  Pedido mínimo
                  <input
                    name="minimum"
                    type="number"
                    min="0"
                    step=".01"
                    defaultValue={selected.minimum_order}
                  />
                </label>
                <label>
                  Tarifa de entrega
                  <input
                    name="fee"
                    type="number"
                    min="0"
                    step=".01"
                    defaultValue={selected.delivery_fee}
                  />
                </label>
                <fieldset className="node-location-fields">
                  <legend>Ubicación para entregas</legend>
                  <p>Se usa para calcular distancia y cobertura. Debe ser la ubicación real del nodo.</p>
                  <label>Dirección<input name="address" required minLength="5" maxLength="500" defaultValue={selected.location?.address || ""}/></label>
                  <div>
                    <label>Latitud<input name="latitude" required type="number" min="-90" max="90" step="any" defaultValue={selected.location?.latitude ?? ""}/></label>
                    <label>Longitud<input name="longitude" required type="number" min="-180" max="180" step="any" defaultValue={selected.location?.longitude ?? ""}/></label>
                  </div>
                </fieldset>
                <div className="node-form-actions"><button type="reset" className="secondary">Descartar</button><button className="primary">Guardar cambios</button></div>
              </form>
            ) : <div><div className="node-form-heading"><div><small>UBICACIÓN OPERATIVA</small><h2>{selected.name}</h2></div><StatusBadge status={selected.status}>{readableStatus(selected.status)}</StatusBadge></div><dl className="node-summary"><div><dt>Acepta pedidos</dt><dd>{selected.accepts_orders ? "Sí" : "No"}</dd></div><div><dt>Cobertura</dt><dd>{selected.coverage_radius_km} km</dd></div><div><dt>Capacidad diaria</dt><dd>{selected.daily_capacity}</dd></div><div><dt>Pedido mínimo</dt><dd>{selected.minimum_order}</dd></div><div><dt>Tarifa de entrega</dt><dd>{selected.delivery_fee}</dd></div></dl></div>
          ) : (
            <div className="operation-empty"><h2>Selecciona un nodo</h2><p>Verás aquí su configuración operativa.</p></div>
          )}
        </aside>
      </div>
    </section>
  );
}
