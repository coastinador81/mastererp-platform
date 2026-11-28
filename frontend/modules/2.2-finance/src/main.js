import {mountWorkspace} from '../../../app-shell/src/Shell.jsx';
import '../../../shared/ui/admin-application.css';
import './uonify-theme.css';
import '../../../shared/ui/application-header.css';
import {initializeApplicationTheme} from '../../../shared/ui/application-theme.mjs';
import '../../../shared/ui/application-theme.css';
import {shouldOpenPurchasesPreview,stripDemoFromPurchasesUrl} from './purchasesEntry.mjs';
initializeApplicationTheme();
const query=new URLSearchParams(window.location.search);
const cleaned=stripDemoFromPurchasesUrl(window.location.href,window.location.origin);
if(cleaned)window.history.replaceState({},'',cleaned);
const view=new URLSearchParams(window.location.search).get('vista');
if(shouldOpenPurchasesPreview({view,demo:query.get('demo'),datos:query.get('datos'),accion:query.get('accion'),id:query.get('id'),dev:import.meta.env.DEV||import.meta.env.MODE==='dev',pathname:window.location.pathname,hash:window.location.hash})){
 import('./local/PurchasesPreview.jsx').then(({mountPurchasesPreview})=>mountPurchasesPreview(document.getElementById('root')));
}else{
 mountWorkspace(document.getElementById('root'),{independent:true});
}
