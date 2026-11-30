import React,{useState} from 'react';
import FinanceIcon from '../../../src/FinanceIcon.jsx';
import SupplierRow from './SupplierRow.jsx';
import useSupplierDirectory from './useSupplierDirectory.jsx';
import {matchesSupplier} from './supplierSearch.mjs';

export default function SupplierDirectory({data,workspace,base,navigate,reload,hasPrevious,onPrevious,onNext,endpoint,plural='proveedores'}){
  const [term,setTerm]=useState(''),[page,setPage]=useState(0),[retry,setRetry]=useState(0);
  const searching=Boolean(term.trim()),loadCompleteDirectory=plural==='proveedores';
  const directory=useSupplierDirectory({workspace,endpoint,enabled:searching||loadCompleteDirectory,reload:reload+':'+retry});
  const allRows=loadCompleteDirectory?(directory.items||[]):data.items;
  const orderedRows=loadCompleteDirectory?[...allRows].sort((a,b)=>(a.nombre||'').localeCompare(b.nombre||'','es',{sensitivity:'base'})||a.id.localeCompare(b.id)):allRows;
  const searchableRows=loadCompleteDirectory?orderedRows:directory.items||[];
  const matches=searching?searchableRows.filter(row=>matchesSupplier(row,term)):orderedRows;
  const pageSize=loadCompleteDirectory?15:10,rows=matches.slice(page*pageSize,(page+1)*pageSize);
  const working=(searching||loadCompleteDirectory)&&directory.loading,failed=(searching||loadCompleteDirectory)&&directory.error;
  const localPaging=searching||loadCompleteDirectory;
  const previous=localPaging?page>0:hasPrevious,next=localPaging?(page+1)*pageSize<matches.length:Boolean(data.next_cursor);
  const count=searching?`Mostrando ${rows.length} de ${matches.length} coincidencias.`:loadCompleteDirectory?`Mostrando ${rows.length} de ${matches.length} proveedores.`:`Mostrando ${rows.length} ${plural}${hasPrevious||data.next_cursor?' en esta página':''}.`;
  return <div className="panel supplier-directory-panel">
    <label className="supplier-search"><FinanceIcon name="search"/><input type="search" aria-label={'Buscar '+plural} placeholder="Buscar por nombre, código o identificación fiscal" value={term} onChange={event=>{setTerm(event.target.value);setPage(0);}}/></label>
    {failed&&<div className="notice error" role="alert">{searching?'No se pudo completar la búsqueda.':'No se pudo cargar el listado completo.'} <button type="button" className="secondary" onClick={()=>setRetry(value=>value+1)}>{searching?'Reintentar búsqueda':'Reintentar carga'}</button></div>}
    <div className="table-scroll" aria-busy={working}><table className="suppliers-table"><thead><tr><th>Código</th><th>Nombre</th><th>Identificación fiscal</th><th>Correo</th><th>Teléfono</th></tr></thead><tbody>
      {!working&&!failed&&rows.map(row=><SupplierRow key={row.id} row={row} path={base+'/'+row.id} navigate={navigate}/>)}
    </tbody></table></div>
    {!working&&!failed&&rows.length===0&&<p className="empty">{searching?'No se encontraron '+plural+' para esta búsqueda.':'No hay '+plural+' registrados en este espacio.'}</p>}
    <div className="pagination supplier-pagination"><span role="status">{working?'Cargando '+plural+' del espacio…':failed?(searching?'Búsqueda no disponible.':'Listado no disponible.'):count}</span><div className="supplier-page-controls">
      <button type="button" className="secondary" disabled={working||failed||!previous} onClick={()=>localPaging?setPage(value=>value-1):onPrevious()}>Anterior</button>
      <button type="button" className="secondary" disabled={working||failed||!next} onClick={()=>localPaging?setPage(value=>value+1):onNext()}>Siguiente</button>
    </div></div>
  </div>;
}
