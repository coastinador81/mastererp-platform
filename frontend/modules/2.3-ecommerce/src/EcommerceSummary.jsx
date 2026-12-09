import React,{useCallback,useEffect,useMemo,useRef,useState}from'react';
import LoadingState from '../../../shared/loading-state/LoadingState.jsx';
import {summarizeOperations} from './summaryView.mjs';
import FinanceIcon from '../../2.2-finance/src/FinanceIcon.jsx';
import{canOpenOperationsRoute}from'./access.mjs';
import{money,statusLabel,STATUS}from'../2.3.1-orders/src/orderView.js';
import StatusBadge from'../../../shared/status-badge/StatusBadge.jsx';
import{collectCursorPages,collectOffsetPages}from'./operationPages.mjs';

const call=(runtime,path)=>runtime.request(runtime.api+path,{headers:{'X-Tenant-Id':runtime.tenant,'Content-Type':'application/json'}});
const endpoints={orders:'orders',preparation:'preparations',routes:'routes'};
// This in-memory cache intentionally lasts until the browser reloads. Navigating
// between modules must not make the dashboard look as if it is constantly polling.
const summaryCache=new Map();

export default function EcommerceSummary(props){
  const {runtime,context}=props;
  return <SummarySession key={`${runtime.api}:${runtime.tenant}:${runtime.company}:${Object.keys(endpoints).map(route=>canOpenOperationsRoute(context,route)).join(':')}`} {...props}/>;
}
function SummarySession({context,runtime,navigate,cache=true}){
  const scoped=typeof cache==='object';
  const storage=scoped?cache:cache?summaryCache:null;
  const cacheKey=JSON.stringify([runtime.api,runtime.tenant,runtime.company,...Object.keys(endpoints).map(route=>canOpenOperationsRoute(context,route))]);
  const cached=storage?.get(cacheKey);
  const[data,setData]=useState(cached?.data||{orders:[],preparation:[],routes:[]}),[loading,setLoading]=useState(!cached),[error,setError]=useState(cached?.error||''),[failed,setFailed]=useState(cached?.failed||[]),[updated,setUpdated]=useState(cached?new Date(cached.updated):null);
  const[recent,setRecent]=useState(cached?.data.orders.slice(0,5)??null);
  const refs=useRef({context,runtime}),active=useRef(false),pending=useRef(false);
  refs.current={context,runtime};
  const load=useCallback(async(force=false)=>{
    if(pending.current)return;
    const {runtime,context}=refs.current;
    if(!runtime.company){setLoading(false);setError('Selecciona una empresa para consultar su operación.');return;}
    if(force)runtime.invalidateReads?.();
    const available=storage?.get(cacheKey);
    if(!force&&available&&(!scoped||Date.now()-available.updated<cache.maxAge)){setData(available.data);setRecent(available.data.orders.slice(0,5));setFailed(available.failed);setError(available.error);setUpdated(new Date(available.updated));setLoading(false);return;}
    const generation=storage?.get('generation');
    pending.current=true;setLoading(true);setError('');
    try{
      const settled=await Promise.allSettled(Object.entries(endpoints).map(async([route,path])=>{
        if(!canOpenOperationsRoute(context,route))return[route,[]];
        const base=`/v1/companies/${runtime.company}/${path}`;
        if(route==='orders'){
          const orders=await collectCursorPages(async(cursor,limit)=>{
            const page=await call(runtime,`${base}?limit=${limit}${cursor?`&cursor=${encodeURIComponent(cursor)}`:''}`);
            if(scoped&&!cursor&&active.current&&generation===storage.get('generation')&&Array.isArray(page.items)){
              setRecent(page.items.slice(0,5));
            }
            return page;
          });
          return[route,orders];
        }
        const items=await collectOffsetPages((offset,limit)=>call(runtime,`${base}?limit=${limit}&offset=${offset}`));
        return[route,items];
      }));
      if(active.current){
        const next={orders:[],preparation:[],routes:[]},failed=[];
        settled.forEach((result,index)=>{const route=Object.keys(endpoints)[index];if(result.status==='fulfilled')next[result.value[0]]=result.value[1];else failed.push(route);});
        const error=failed.length?`No se pudo actualizar: ${failed.map(value=>({orders:'Pedidos',preparation:'Preparación',routes:'Rutas'}[value])).join(', ')}. Los demás datos sí están actualizados.`:'',updated=Date.now();
        if(!scoped||(!failed.length&&generation===storage.get('generation')))storage?.set(cacheKey,{data:next,failed,error,updated});
        setData(next);setRecent(next.orders.slice(0,5));setFailed(failed);setUpdated(new Date(updated));setError(error);
      }
    }catch{if(active.current)setError('No pudimos actualizar el resumen. Intenta de nuevo.');}
    finally{pending.current=false;if(active.current)setLoading(false);}
  },[storage,cacheKey,scoped]);
  useEffect(()=>{active.current=true;void load();return()=>{active.current=false;};},[load]);
  const orders=data.orders,summary=summarizeOperations(data),available=(!loading||scoped)&&updated;
  const value=(route,result)=>!canOpenOperationsRoute(context,route)?'Sin acceso':failed.includes(route)?'No disponible':available?result:'—';
  const canReadOrders=canOpenOperationsRoute(context,'orders')&&!failed.includes('orders');
  const showRecent=canReadOrders&&(available||(scoped&&recent!==null));
  const counts=useMemo(()=>Object.fromEntries(Object.keys(STATUS).map(status=>[status,orders.filter(order=>order.status===status).length])),[orders]);
  const metrics=[['Pedidos de hoy',value('orders',summary.todayCount),'Recibidos desde la medianoche','order','blue'],['En preparación',value('preparation',summary.preparing),'Pedidos que se están preparando ahora','document','orange'],['En reparto',value('orders',summary.delivering),failed.includes('routes')?'Rutas no disponibles':available&&canOpenOperationsRoute(context,'routes')?`${summary.activeRoutes} ${summary.activeRoutes===1?'ruta activa':'rutas activas'}`:'Pedidos en camino al cliente','sales','violet'],['Importe de pedidos de hoy',value('orders',summary.amounts.map(([currency,total])=>money(total,currency)).join(' · ')||'Sin importe'),'Sin cancelados · aún no son cobros confirmados','summary','green']];
  const flow=[['CONFIRMED','Confirmados','blue'],['PREPARING','En preparación','violet'],['OUT_FOR_DELIVERY','En ruta','orange'],['DELIVERED','Entregados','green']],total=flow.reduce((sum,[key])=>sum+(counts[key]||0),0);
  const visible=[['orders','order','Gestionar pedidos','Revisa y actualiza el estado de cada pedido'],['preparation','document','Preparar productos','Organiza los pedidos antes del despacho'],['routes','sales','Planificar rutas','Consulta y organiza las entregas'],['nodes','supplier','Configurar nodos','Administra ubicaciones y capacidades']].filter(([route])=>canOpenOperationsRoute(context,route));
  return <section className="ops-modern ops-summary"><div className="ops-page-heading"><div><nav>E-commerce <span>/</span> Operaciones</nav><h1>Resumen de operaciones</h1><p>Estado actual de pedidos, preparación, rutas y nodos.</p></div><button className="ops-button secondary" onClick={()=>void load(true)} disabled={loading}><span aria-hidden="true">↻</span>{loading?'Actualizando…':'Actualizar'}</button></div>
    {error?<p className="notice error" role="alert">{error}</p>:null}{updated&&!error&&!loading?<p>Actualizado a las {updated.toLocaleTimeString('es')}.</p>:null}<div className="ops-metrics">{metrics.map(([label,value,meta,icon,tone])=><article key={label}><span className={`ops-metric-icon ${tone}`}><FinanceIcon name={icon}/></span><div><small>{label}</small><strong>{value}</strong><em>{meta}</em></div></article>)}</div>
    {loading&&!available?<LoadingState label="Actualizando resumen…"/>:null}
    {showRecent?<>
    <div className="ops-dashboard-grid"><article className="ops-panel"><header><div><h2>Pedidos recientes</h2><p>Últimos movimientos registrados</p></div><button onClick={()=>navigate('orders')}>Ver todos →</button></header><div className="ops-recent-orders">{(recent??orders.slice(0,5)).map(order=><a key={order.id} href={runtime.orderHref?.(order.id) ?? `#/orders/${encodeURIComponent(order.id)}/view`}><span className="ops-row-icon"><FinanceIcon name="order"/></span><span><strong>{order.number}</strong><small>{order.customer_snapshot?.name||'Cliente del pedido'} · {order.items?.length||0} productos</small></span><b>{money(order.total,order.currency)}</b><StatusBadge status={order.status}>{statusLabel(order.status)}</StatusBadge><span>›</span></a>)}{!(recent??orders).length&&!loading?<p className="ops-empty">No hay pedidos registrados.</p>:null}</div></article>
      {available?<article className="ops-panel ops-flow"><header><div><h2>Flujo de pedidos</h2><p>Distribución actual</p></div></header><div className="ops-donut-wrap"><div className="ops-donut" style={{background:donutGradient(flow,counts,total)}}><span><strong>{total}</strong><small>pedidos</small></span></div><div className="ops-legend">{flow.map(([key,label,tone])=><span key={key}><i className={tone}/>{label}<b>{counts[key]||0}</b></span>)}</div></div>{canOpenOperationsRoute(context,'preparation')?<button className="ops-button secondary full" onClick={()=>navigate('preparation')}>Gestionar preparación</button>:null}</article>:null}</div>
    </>:null}<article className="ops-panel ops-quick"><header><div><h2>Accesos rápidos</h2><p>Continúa con tus tareas frecuentes</p></div></header><div>{visible.map(([route,icon,title,description])=><button key={route} onClick={()=>navigate(route)}><span className="ops-row-icon"><FinanceIcon name={icon}/></span><span><strong>{title}</strong><small>{description}</small></span><b>›</b></button>)}</div></article></section>;
}
function donutGradient(flow,counts,total){if(!total)return'#e8edf5';const colors={blue:'#1685eb',violet:'#7161e8',orange:'#f4a340',green:'#32b477'};let current=0;return`conic-gradient(${flow.map(([key,,tone])=>{const start=current;current+=(counts[key]||0)/total*100;return`${colors[tone]} ${start}% ${current}%`;}).join(',')})`;}
