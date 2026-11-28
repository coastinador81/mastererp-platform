// Compras (solicitudes-compra) siempre abre la pantalla real; la demo solo cubre Resumen y Sugerencias con ?demo=compras.
export const isRealPurchasesView=view=>view==='solicitudes-compra';
export function shouldOpenPurchasesPreview({view,demo,datos,accion,id,dev,pathname='/',hash=''}){
 if(!dev||datos==='reales'||isRealPurchasesView(view)||id||(accion&&!(view==='sugerencias-compras'&&accion==='crear')))return false;
 const resolved=view||(demo==='compras'&&pathname==='/'&&!hash?'resumen-compras':'');
 return resolved==='resumen-compras'||resolved==='sugerencias-compras';
}
export function stripDemoFromPurchasesUrl(href,base='http://127.0.0.1'){
 const url=new URL(href,base);
 if(url.searchParams.get('vista')!=='solicitudes-compra')return null;
 if(!url.searchParams.has('demo')&&!url.searchParams.has('compra_demo'))return null;
 url.searchParams.delete('demo');url.searchParams.delete('compra_demo');
 return url.pathname+url.search+url.hash;
}
