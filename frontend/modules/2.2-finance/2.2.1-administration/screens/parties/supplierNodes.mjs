export function selectedSupplierNodes(ids){
 if(!Array.isArray(ids)||ids.length<1||ids.length>100)throw new Error('Selecciona entre 1 y 100 nodos de la empresa activa.');
 if(ids.some(id=>typeof id!=='string'||!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(id)))throw new Error('Revisa los nodos seleccionados.');
 const normalized=ids.map(id=>id.toLowerCase());
 if(new Set(normalized).size!==normalized.length)throw new Error('No selecciones el mismo nodo más de una vez.');
 return normalized.sort();
}

export function supplierVisitDays(ids,days){
 const nodes=selectedSupplierNodes(ids),result={};
 for(const id of nodes){const value=String(days?.[id]??'');if(!/^[1-7]$/.test(value))throw new Error('Selecciona el día de visita para cada nodo.');result[id]=Number(value);}
 return result;
}
