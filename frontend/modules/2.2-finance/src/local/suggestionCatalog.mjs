const error=message=>new Error(message);
async function pages(request,api,path,tenant,signal){
 const result=[];
 for(let offset=0;offset<2000;offset+=100){
  const data=await request(api+path+'?status=ACTIVE&limit=100&offset='+offset,{signal,headers:{'X-Tenant-Id':tenant}});
  if(!Array.isArray(data.items)||data.items.some(x=>typeof x.id!=='string'||typeof x.name!=='string'))throw error('Respuesta de Catálogo inválida.');
  result.push(...data.items);
  if(data.items.length<100||Number.isInteger(data.total)&&result.length>=data.total)return result;
 }
 throw error('El directorio supera 2.000 registros. Se requiere búsqueda de Catálogo por proveedor; no se muestran resultados parciales.');
}
export function loadSuggestionSuppliers({request,api,tenant,signal}){
 return pages(request,api,'/v1/catalog/suppliers',tenant,signal);
}
export async function loadSupplierProducts({request,api,tenant,supplierId,signal}){
 if(!supplierId)return [];
 const products=await pages(request,api,'/v1/products',tenant,signal),matches=[];
 // The directory exposes only the preferred supplier. Details are required for secondary suppliers.
 for(let offset=0;offset<products.length;offset+=4){
  const batch=await Promise.all(products.slice(offset,offset+4).map(p=>request(api+'/v1/products/'+encodeURIComponent(p.id),{signal,headers:{'X-Tenant-Id':tenant}})));
  for(const product of batch){
   if(!product||typeof product.id!=='string'||typeof product.name!=='string'||!Array.isArray(product.suppliers))throw error('Relaciones del producto inválidas.');
   const relation=product.suppliers.find(s=>s.id===supplierId);
   if(!relation||product.status!=='ACTIVE')continue;
   const cost=decimal(product.attributes?.cost_price),currency=product.attributes?.pricing_currency;
   matches.push({id:product.id,name:product.name,code:product.code||'',version:product.version,
    cost,currency:['VES','USD','EUR'].includes(currency)?currency:null,
    unit:product.attributes?.sale_unit||'',supplierCode:relation.supplier_code||'',
    costSource:'catalogo.productos.atributos.cost_price'});
  }
 }
 return matches;
}
export function decimal(value){
 if(value===null||value===undefined||value==='')return null;
 const text=String(value);
 return /^\d{1,18}(\.\d{1,6})?$/.test(text)?text:null;
}
function scaled(value){
 const text=decimal(value);if(text===null)return null;
 const [whole,fraction='']=text.split('.');return BigInt(whole)*1000000n+BigInt(fraction.padEnd(6,'0'));
}
function exact(value){
 const whole=value/1000000000000n,fraction=(value%1000000000000n).toString().padStart(12,'0').replace(/0+$/,'');
 return whole.toString()+(fraction?'.'+fraction:'');
}
export function lineCost(quantity,cost){
 const q=scaled(quantity),c=scaled(cost);return q===null||q<=0n||c===null?null:exact(q*c);
}
export function suggestionTotals(lines){
 const groups=new Map();let missing=0;
 for(const line of lines){
  const q=scaled(line.quantity),c=scaled(line.cost);
  if(q===null||q<=0n||c===null||!line.currency){missing++;continue;}
  groups.set(line.currency,(groups.get(line.currency)||0n)+q*c);
 }
 return {groups:[...groups].map(([currency,value])=>({currency,total:exact(value)})),missing};
}
export function displayCost(value,currency){
 if(value===null||value===undefined)return 'Sin costo registrado';
 const [whole,fraction]=String(value).split('.');
 return new Intl.NumberFormat('es-VE').format(BigInt(whole))+(fraction?','+fraction:'')+(currency?' '+(currency==='VES'?'Bs.':currency):' · moneda sin definir');
}
