import {useEffect,useState} from 'react';
import {config} from '../../../../app-shell/src/session.jsx';
import {savedSelection} from '../../../../app-shell/src/workspaceContext.mjs';
import {authorizedFetch,hasStoredSession,restoreSession} from '../../../../shared/auth/cognito.mjs';
import {loadSuggestionNodes} from './suggestionNodes.mjs';

export default function useSuggestionNodes(){
 const [attempt,setAttempt]=useState(0),[state,setState]=useState({items:[],loading:true,error:'',scope:''});
 useEffect(()=>{
  let live=true;const controller=new AbortController(),selection=savedSelection();
  const selectionKey=JSON.stringify(selection),hadStoredSession=hasStoredSession(config);
  setState(old=>({...old,items:[],loading:true,error:''}));
  (async()=>{
   try{
    if(!hasStoredSession(config)||!await restoreSession(config))throw Object.assign(new Error('Accede a Finanzas para consultar los nodos de tu empresa.'),{status:401});
    const result=await loadSuggestionNodes({request:authorizedFetch,identityApi:config.apiUrl,adminApi:config.adminApiUrl,selection,signal:controller.signal});
    if(live&&!controller.signal.aborted&&JSON.stringify(savedSelection())===selectionKey)setState({...result,loading:false,error:''});
   }catch(error){
    if(!live||error.name==='AbortError')return;
    const message=error.status===401?'Tu sesión no está disponible. Accede a Finanzas para consultar los nodos.':error.status===403?'No tienes autorización para consultar los nodos de esta empresa.':error.status===409?error.message:'No se pudieron cargar los nodos. Puedes reintentar.';
    setState({items:[],loading:false,error:message,scope:''});
   }
  })();
  const changed=()=>{if(JSON.stringify(savedSelection())!==selectionKey||(hadStoredSession&&!hasStoredSession(config))){
   controller.abort();setState({items:[],loading:true,error:'',scope:''});setAttempt(n=>n+1);
  }};
  const timer=setInterval(changed,10000);
  const focused=()=>{controller.abort();setState({items:[],loading:true,error:'',scope:''});setAttempt(n=>n+1);};
  window.addEventListener('focus',focused);window.addEventListener('storage',changed);
  return()=>{live=false;controller.abort();clearInterval(timer);window.removeEventListener('focus',focused);window.removeEventListener('storage',changed);};
 },[attempt]);
 return {...state,retry:()=>setAttempt(n=>n+1)};
}
