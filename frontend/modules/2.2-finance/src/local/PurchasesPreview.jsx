import React,{useEffect,useState} from 'react';
import {createRoot} from 'react-dom/client';
import RelatedServicesRail from '../../../../shared/module-launcher/RelatedServicesRail.jsx';
import ApplicationHeader from '../../../../shared/ui/ApplicationHeader.jsx';
import {FinanceAssistantProvider,FinanceAssistantPanel} from '../FinanceAssistant.jsx';
import FinanceNavigation from '../FinanceNavigation.jsx';
import PurchasesSummary from '../../2.2.1-administration/2.2.1.2-gestion-compras/screens/purchases/PurchasesSummary.jsx';
import '../../../../app-shell/src/shell.css';
import './purchasesPreview.css';
import PurchasesListPreview from './PurchasesListPreview.jsx';
import PurchaseSuggestionsPreview from './PurchaseSuggestionsPreview.jsx';
import {readSavedSuggestions,writeSuggestion,suggestionApiError} from './suggestionApi.mjs';
import {savedSelection} from '../../../../app-shell/src/workspaceContext.mjs';

const previewNodes=[{id:'preview-node-a',name:'Nodo de ejemplo A'},{id:'preview-node-b',name:'Nodo de ejemplo B'},{id:'preview-node-c',name:'Nodo de ejemplo C'}];

function PurchasesPreview(){
 const [menu,setMenu]=useState(false);
 const [approvedPurchases,setApprovedPurchases]=useState([]);
 const [manualSuggestions,setManualSuggestions]=useState([]);
 const [savedSuggestions,setSavedSuggestions]=useState([]),[suggestionError,setSuggestionError]=useState(''),[suggestionLoading,setSuggestionLoading]=useState(true);
 const upsertSaved=row=>setSavedSuggestions(old=>[row,...old.filter(s=>s.id!==row.id)]);

 const readView=()=>new URLSearchParams(window.location.search).get('vista')||'resumen-compras';
 const [view,setView]=useState(readView);
 useEffect(()=>{
  if(view!=='sugerencias-compras')return;
  let live=true,epoch=0,selection=JSON.stringify(savedSelection());
  const load=()=>{const attempt=++epoch,key=selection;setSavedSuggestions([]);setSuggestionLoading(true);readSavedSuggestions().then(result=>{if(live&&attempt===epoch&&JSON.stringify(savedSelection())===key){setSavedSuggestions(result.items);setSuggestionError('');setSuggestionLoading(false);}}).catch(error=>{if(live&&attempt===epoch){setSuggestionError(suggestionApiError(error));setSuggestionLoading(false);}});};
  const changed=()=>{const next=JSON.stringify(savedSelection());if(next===selection)return;selection=next;setManualSuggestions([]);load();};
  load();const timer=setInterval(changed,10000);window.addEventListener('focus',changed);window.addEventListener('storage',changed);
  return()=>{live=false;epoch++;clearInterval(timer);window.removeEventListener('focus',changed);window.removeEventListener('storage',changed);};
 },[view]);
 useEffect(()=>{const back=()=>{setView(readView());setMenu(false);};window.addEventListener('popstate',back);return()=>window.removeEventListener('popstate',back);},[]);
 const navigate=path=>{const next=path.split('/').at(-1);if(!['resumen-compras','solicitudes-compra','sugerencias-compras'].includes(next)){window.location.assign('/?vista='+encodeURIComponent(next));return;}window.history.pushState({},'', '/?demo=compras&vista='+next);setView(next);setMenu(false);};
 return <FinanceAssistantProvider path={view}><div className="integrated-app purchases-local-preview"><a className="skip-link" href="#purchase-preview-content">Saltar al contenido</a>
  <ApplicationHeader currentApp="finance" brand="Finanzas" brandHref="/?demo=compras&vista=resumen-compras" menuOpen={menu} onToggleMenu={()=>setMenu(!menu)}><a className="secondary finance-header-config" href="/?vista=configuracion">Configuración</a></ApplicationHeader>
  <div className="integrated-layout"><div className="finance-service-rail"><RelatedServicesRail currentApp="finance"/></div><aside className={'integrated-nav '+(menu?'is-open':'')} aria-label="Navegación principal"><FinanceNavigation configurationNav onClose={()=>setMenu(false)} previewOnly allowed={false} path={'/modulos/finanzas/administracion/'+view} navigate={navigate}/></aside>{menu&&<button type="button" className="finance-nav-scrim" aria-label="Cerrar menu de Finanzas" onClick={()=>setMenu(false)}/>}<main id="purchase-preview-content" className="integrated-content" tabIndex={-1}>{view==='sugerencias-compras'?<PurchaseSuggestionsPreview suggestions={[...savedSuggestions,...manualSuggestions]} serviceError={suggestionError} loading={suggestionLoading} onCreate={row=>setManualSuggestions(old=>[...old,row])} onSave={async row=>{const saved=await writeSuggestion('create',row);setManualSuggestions(old=>old.filter(s=>s.id!==row.id));upsertSaved(saved);return saved;}} onDelete={async row=>{if(row.localOnly)setManualSuggestions(old=>old.filter(s=>s.id!==row.id));else upsertSaved(await writeSuggestion('cancel',row));}} onUpdate={async row=>{if(row.localOnly)setManualSuggestions(old=>old.map(s=>s.id===row.id?row:s));else upsertSaved(await writeSuggestion('update',row));}} onApprove={async (row,metadata)=>{const saved=await writeSuggestion('approve',row,metadata);upsertSaved(saved);return saved;}}/>:view==='solicitudes-compra'?<PurchasesListPreview key={view} approvedPurchases={approvedPurchases} nodes={previewNodes} kind="purchases"/>:<PurchasesSummary nodes={previewNodes}/>}</main><FinanceAssistantPanel/></div>
 </div></FinanceAssistantProvider>;
}
export function mountPurchasesPreview(element){createRoot(element).render(<PurchasesPreview/>);}
