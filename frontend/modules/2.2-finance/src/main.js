import {mountWorkspace} from '../../../app-shell/src/Shell.jsx';
import '../../../shared/ui/admin-application.css';
import './uonify-theme.css';
import '../../../shared/ui/application-header.css';
import {initializeApplicationTheme} from '../../../shared/ui/application-theme.mjs';
import '../../../shared/ui/application-theme.css';
initializeApplicationTheme();
const query=new URLSearchParams(window.location.search);
const devPreview=import.meta.env.DEV||import.meta.env.MODE==='dev';
const suggestionsRequested=devPreview&&query.get('vista')==='sugerencias-compras';
const suggestionCreate=devPreview&&query.get('vista')==='sugerencias-compras'&&query.get('accion')==='crear';
const demoRequested=devPreview&&query.get('demo')==='compras'&&window.location.pathname==='/'&&!window.location.hash&&!query.has('id')&&(!query.has('accion')||suggestionCreate);
if(suggestionsRequested||(query.get('datos')!=='reales'&&((import.meta.env.DEV&&query.get('vista')!=='solicitudes-compra')||demoRequested)&&['resumen-compras','solicitudes-compra','sugerencias-compras'].includes(query.get('vista')||(demoRequested?'resumen-compras':''))&&!query.has('id')&&(!query.has('accion')||suggestionCreate))){
 import('./local/PurchasesPreview.jsx').then(({mountPurchasesPreview})=>mountPurchasesPreview(document.getElementById('root')));
}else{
 mountWorkspace(document.getElementById('root'),{independent:true});
}
