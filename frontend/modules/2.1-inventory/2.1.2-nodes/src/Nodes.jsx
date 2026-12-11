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
export default function Nodes({ runtime, recordId }) {
  const [items, setItems] = useState([]),
    [selected, setSelected] = useState(null),
    [usage, setUsage] = useState({}),
    [loading, setLoading] = useState(true),
    [error, setError] = useState(""),
    [notice,setNotice]=useState(""),
    [creating,setCreating]=useState(false),
    [showArchived,setShowArchived]=useState(false),
    [busy,setBusy]=useState(false),
    write = runtime.permissions.includes("operations.nodes.write");
  const load = useCallback(async () => {
    setLoading(true);
    try {
      const rows = (await call(runtime, `/v1/companies/${runtime.company}/nodes${showArchived?"?status=ARCHIVED":""}`)).items.filter((node)=>showArchived||node.status!=="ARCHIVED");
      const canReadOrders=runtime.permissions.includes("operations.orders.read"),canReadPreparation=runtime.permissions.includes("operations.preparation.read"),canReadRoutes=runtime.permissions.includes("operations.routes.read");
      const [orders,preparations,routes]=await Promise.all([canReadOrders?collectCursorPages((cursor,limit)=>call(runtime,`/v1/companies/${runtime.company}/orders?limit=${limit}${cursor?`&cursor=${encodeURIComponent(cursor)}`:""}`)):[],canReadPreparation?collectOffsetPages((offset,limit)=>call(runtime,`/v1/companies/${runtime.company}/preparations?limit=${limit}&offset=${offset}`)):[],canReadRoutes?collectOffsetPages((offset,limit)=>call(runtime,`/v1/companies/${runtime.company}/routes?limit=${limit}&offset=${offset}`)):[]]);
      setUsage(operationalOrdersByNode({orders,preparations,routes,today:localDateKey()}));
      const requested = recordId ?? detailFromHash("nodes");
      setItems(rows);
      setSelected((current) => rows.find((x) => x.id === (requested || current?.id)) || rows[0] || null);
      setError("");
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }, [runtime,showArchived,recordId]);
  useEffect(() => {
    if (runtime.company) load();
  }, [runtime.company,showArchived,recordId]);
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
            opening_time: String(f.get("opening_time") || ""),
            closing_time: String(f.get("closing_time") || ""),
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
  async function createNode(e) {
    e.preventDefault();const f=new FormData(e.currentTarget);setBusy(true);setError("");
    try {const node=await call(runtime,`/v1/companies/${runtime.company}/nodes`,{method:"POST",headers:{"Idempotency-Key":crypto.randomUUID()},body:JSON.stringify({code:String(f.get("code")).trim(),name:String(f.get("name")).trim(),branch_type:String(f.get("branch_type")),country_code:String(f.get("country_code")).trim().toUpperCase(),location:{address:String(f.get("address")).trim(),latitude:Number(f.get("latitude")),longitude:Number(f.get("longitude"))}})});setCreating(false);setNotice("Nodo creado en borrador.");await load();setSelected(node);} catch(x){setError(x.message);} finally{setBusy(false);}
  }
  async function nodeAction(kind) {
    const archive=kind==="archive",reason=archive?window.prompt("Motivo del archivado lógico:",""):null;
    if(archive&&(!reason||reason.trim().length<3))return;
    if(!archive&&!window.confirm("Solo se eliminará si sigue en borrador y no tiene historial. ¿Continuar?"))return;
    setBusy(true);setError("");try{await call(runtime,`/v1/companies/${runtime.company}/nodes/${selected.id}${archive?"/archive":""}`,{method:archive?"POST":"DELETE",body:JSON.stringify({version:selected.version,...(archive?{reason:reason.trim()}:{})})});setNotice(archive?"Nodo archivado; su historial se conserva.":"Nodo borrador eliminado.");setSelected(null);await load();}catch(x){setError(x.message);}finally{setBusy(false);}
  }
  async function restoreNode() {
    const reason=window.prompt("Motivo para desarchivar este nodo:","Reapertura operativa");
    if(!reason||reason.trim().length<3)return;
    setBusy(true);setError("");
    try{await call(runtime,`/v1/companies/${runtime.company}/nodes/${selected.id}/restore`,{method:"POST",body:JSON.stringify({version:selected.version,reason:reason.trim()})});setNotice("Nodo desarchivado como borrador. Revisa su configuración antes de activarlo.");setShowArchived(false);setSelected(null);}catch(x){setError(x.message);}finally{setBusy(false);}
  }
  async function transitionNode(status) {
    if(status==="ACTIVE"&&!selected.accepts_orders){setError("Guarda primero la opción “Acepta pedidos” para activar este nodo.");return;}
    const labels={ACTIVE:"activación",PAUSED:"pausa",SUSPENDED:"suspensión"};
    const reason=window.prompt(`Motivo de la ${labels[status]||"transición"}:`,"Configuración operativa");
    if(!reason?.trim())return;
    setBusy(true);setError("");
    try{
      const node=await call(runtime,`/v1/companies/${runtime.company}/nodes/${selected.id}/transitions`,{method:"POST",body:JSON.stringify({version:selected.version,status,reason:reason.trim()})});
      setSelected(node);setNotice(status==="ACTIVE"?"Nodo activado y disponible para operar.":status==="PAUSED"?"Nodo pausado.":"Nodo suspendido.");await load();
    }catch(x){setError(x.message);}finally{setBusy(false);}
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
        <div className="node-heading-actions">{write&&!showArchived?<button className="primary" onClick={()=>setCreating(value=>!value)}>{creating?"Cerrar":"+ Nuevo nodo"}</button>:null}<button type="button" className={showArchived?"primary":"secondary"} aria-pressed={showArchived} onClick={()=>{setCreating(false);setShowArchived(value=>!value);}}>{showArchived?"Ver activos":"Archivados"}</button><button disabled={loading} onClick={()=>{runtime.invalidateReads?.();void load();}}>{loading ? "Actualizando…" : "Actualizar"}</button></div>
      </div>
      {creating?<form className="panel node-create-form" onSubmit={createNode}><h2>Nuevo nodo operativo</h2><p>Se crea como sucursal organizacional y nodo en una sola operación.</p><div className="node-create-grid"><label>Código<input name="code" required maxLength="50"/></label><label>Nombre<input name="name" required minLength="2" maxLength="200"/></label><label>Tipo<select name="branch_type" defaultValue="store"><option value="store">Tienda</option><option value="warehouse">Almacén</option><option value="distribution_center">Centro de distribución</option></select></label><label>País (ISO)<input name="country_code" required minLength="2" maxLength="2" defaultValue="VE"/></label><label className="wide">Dirección<input name="address" required minLength="5" maxLength="500"/></label><label>Latitud<input name="latitude" required type="number" min="-90" max="90" step="any"/></label><label>Longitud<input name="longitude" required type="number" min="-180" max="180" step="any"/></label></div><button className="primary" disabled={busy}>{busy?"Creando…":"Crear nodo"}</button></form>:null}
      <div className="operation-master-detail">
        <div className="panel operation-list">
          <header><div><h2>{showArchived?"Nodos archivados":"Ubicaciones operativas"}</h2><p>{items.length} nodos encontrados</p></div></header>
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
          {loading ? <LoadingState label="Cargando nodos…"/> : !items.length && <p>{showArchived?"No hay nodos archivados.":"No hay nodos configurados."}</p>}
        </div>
        <aside className="panel operation-detail">
          {selected ? (
            write && selected.status!=="ARCHIVED" ? (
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
                  <legend>Horario operativo</legend>
                  <p>Rutas solo permite planificar franjas dentro de este horario.</p>
                  <div>
                    <label>Apertura<input name="opening_time" required type="time" defaultValue={selected.opening_time?.slice(0,5) || ""}/></label>
                    <label>Cierre<input name="closing_time" required type="time" defaultValue={selected.closing_time?.slice(0,5) || ""}/></label>
                  </div>
                </fieldset>
                <fieldset className="node-location-fields">
                  <legend>Ubicación para entregas</legend>
                  <p>Se usa para calcular distancia y cobertura. Debe ser la ubicación real del nodo.</p>
                  <label>Dirección<input name="address" required minLength="5" maxLength="500" defaultValue={selected.location?.address || ""}/></label>
                  <div>
                    <label>Latitud<input name="latitude" required type="number" min="-90" max="90" step="any" defaultValue={selected.location?.latitude ?? ""}/></label>
                    <label>Longitud<input name="longitude" required type="number" min="-180" max="180" step="any" defaultValue={selected.location?.longitude ?? ""}/></label>
                  </div>
                </fieldset>
                <div className="node-form-actions"><button type="reset" className="secondary">Descartar</button><button className="primary" disabled={busy}>Guardar cambios</button></div>
                <div className="node-lifecycle-actions">
                  {selected.status==="DRAFT"?<button type="button" className="primary" disabled={busy} onClick={()=>void transitionNode("ACTIVE")}>Activar nodo</button>:null}
                  {selected.status==="ACTIVE"?<><button type="button" className="secondary" disabled={busy} onClick={()=>void transitionNode("PAUSED")}>Pausar nodo</button><button type="button" className="secondary" disabled={busy} onClick={()=>void transitionNode("SUSPENDED")}>Suspender nodo</button></>:null}
                  {selected.status==="PAUSED"||selected.status==="SUSPENDED"?<button type="button" className="primary" disabled={busy} onClick={()=>void transitionNode("ACTIVE")}>Reactivar nodo</button>:null}
                </div>
                <div className="node-danger-actions">{selected.status==="DRAFT"?<button type="button" className="danger" disabled={busy} onClick={()=>void nodeAction("delete")}>Eliminar borrador</button>:null}{selected.status!=="ARCHIVED"?<button type="button" className="secondary" disabled={busy} onClick={()=>void nodeAction("archive")}>Archivar nodo</button>:null}</div>
              </form>
            ) : <div><div className="node-form-heading"><div><small>UBICACIÓN OPERATIVA</small><h2>{selected.name}</h2></div><StatusBadge status={selected.status}>{readableStatus(selected.status)}</StatusBadge></div>{selected.status==="ARCHIVED"?<><p className="node-archived-note">Este nodo está archivado y se conserva para auditoría e historial. Puedes desarchivarlo para volver a configurarlo; quedará como borrador y no aceptará pedidos hasta que lo actives.</p>{write?<button type="button" className="primary" disabled={busy} onClick={()=>void restoreNode()}>{busy?"Desarchivando…":"Desarchivar nodo"}</button>:null}</>:null}<dl className="node-summary"><div><dt>Acepta pedidos</dt><dd>{selected.accepts_orders ? "Sí" : "No"}</dd></div><div><dt>Cobertura</dt><dd>{selected.coverage_radius_km} km</dd></div><div><dt>Capacidad diaria</dt><dd>{selected.daily_capacity}</dd></div><div><dt>Pedido mínimo</dt><dd>{selected.minimum_order}</dd></div><div><dt>Tarifa de entrega</dt><dd>{selected.delivery_fee}</dd></div></dl></div>
          ) : (
            <div className="operation-empty"><h2>Selecciona un nodo</h2><p>Verás aquí su configuración operativa.</p></div>
          )}
        </aside>
      </div>
    </section>
  );
}
