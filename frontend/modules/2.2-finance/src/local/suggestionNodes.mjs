import {validContext,selectedCompany} from '../../../../app-shell/src/workspaceContext.mjs';

export async function resolveSuggestionContext({request,identityApi,adminApi,selection,signal}){
 const fail=(status,message)=>Object.assign(new Error(message),{status});
 if(!selection.tenant)throw fail(409,'Selecciona un espacio en Finanzas antes de crear la sugerencia.');
 const response=await request(identityApi+'/v1/uonify/spaces?tenant_id='+encodeURIComponent(selection.tenant),{signal});
 const context=response.context;
 if(!validContext(context,selection.tenant))throw fail(403,'El contexto autorizado no está disponible.');
 const company=selectedCompany(context,selection.company);
 if(!company)throw fail(409,'Selecciona una empresa en Finanzas antes de crear la sugerencia.');
 if(selection.company&&company!==selection.company)throw fail(403,'La empresa seleccionada ya no está autorizada.');
 if(!context.modules.includes('erp.finance')||!context.permissions.includes('administration.purchases.read'))throw fail(403,'No tienes acceso a Compras en esta empresa.');
 return {scope:selection.tenant+':'+company,tenant:selection.tenant,company,companyName:context.companies.find(c=>c.id===company).name};
}

export async function loadSuggestionNodes({request,identityApi,adminApi,selection,signal}){
 const fail=(status,message)=>Object.assign(new Error(message),{status});
 const resolved=await resolveSuggestionContext({request,identityApi,selection,signal});
 const company=resolved.company;
 const data=await request(adminApi+'/v1/companies/'+encodeURIComponent(company)+'/nodes?limit=100',{
  signal,headers:{'X-Tenant-Id':selection.tenant},
 });
 if(!Array.isArray(data.items)||data.items.some(n=>typeof n.id!=='string'||typeof n.name!=='string'||!n.name.trim()))throw fail(502,'La respuesta del directorio de nodos no es válida.');
 if(data.items.some(n=>n.company_id&&n.company_id!==company))throw fail(502,'El directorio no corresponde a la empresa activa.');
 return {...resolved,
  items:data.items.filter(n=>n.status!=='ARCHIVED'),limited:data.items.length===100};
}
