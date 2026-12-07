import {useEffect,useState} from 'react';
import {authorizedFetch} from '../../../../shared/auth/cognito.mjs';
import {config} from '../../../../app-shell/src/session.jsx';
import {loadSuggestionSuppliers,loadSupplierProducts} from './suggestionCatalog.mjs';

export default function useSuggestionCatalog(directory,supplierId,enabled){
 const [revision,setRevision]=useState(0),[suppliers,setSuppliers]=useState({items:[],loading:false,error:'',key:''}),[products,setProducts]=useState({items:[],loading:false,error:'',key:''});
 const scope=!directory.loading&&!directory.error?directory.scope:'';
 useEffect(()=>{
  const controller=new AbortController();let live=true;
  setSuppliers({items:[],loading:Boolean(scope&&enabled),error:'',key:scope});
  if(scope&&enabled)loadSuggestionSuppliers({request:authorizedFetch,api:config.adminApiUrl,tenant:directory.tenant,signal:controller.signal})
   .then(items=>{if(live)setSuppliers({items,loading:false,error:'',key:scope});})
   .catch(error=>{if(live&&error.name!=='AbortError')setSuppliers({items:[],loading:false,key:scope,error:error.status===403?'No tienes permiso para leer el catálogo de proveedores.':'No se pudieron cargar los proveedores. Reintenta.'});});
  return()=>{live=false;controller.abort();};
 },[scope,enabled,revision]);
 const currentSuppliers=enabled&&scope&&suppliers.key===scope?suppliers:{items:[],loading:Boolean(scope&&enabled),error:''};
 const authorizedSupplier=currentSuppliers.items.some(s=>s.id===supplierId)?supplierId:'';
 const productKey=scope+':'+authorizedSupplier;
 useEffect(()=>{
  const controller=new AbortController();let live=true;
  setProducts({items:[],loading:Boolean(scope&&enabled&&authorizedSupplier),error:'',key:productKey});
  if(scope&&enabled&&authorizedSupplier)loadSupplierProducts({request:authorizedFetch,api:config.adminApiUrl,tenant:directory.tenant,supplierId:authorizedSupplier,signal:controller.signal})
   .then(items=>{if(live)setProducts({items,loading:false,error:'',key:productKey});})
   .catch(error=>{if(live&&error.name!=='AbortError')setProducts({items:[],loading:false,key:productKey,error:error.status===403?'No tienes permiso para consultar los productos asociados.':error.message||'No se pudieron cargar los productos.'});});
  return()=>{live=false;controller.abort();};
 },[scope,enabled,authorizedSupplier,revision]);
 const currentProducts=scope&&enabled&&authorizedSupplier&&products.key===productKey?products:{items:[],loading:Boolean(scope&&enabled&&authorizedSupplier),error:''};
 return {suppliers:currentSuppliers,products:currentProducts,retry:()=>setRevision(n=>n+1)};
}
