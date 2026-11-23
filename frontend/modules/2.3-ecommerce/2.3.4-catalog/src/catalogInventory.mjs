import {catalogRequest} from './catalogModel.mjs';

function finiteQuantity(value) {
  const quantity = Number(value);
  return Number.isFinite(quantity) ? quantity : 0;
}

export function aggregateProductStock(inventories) {
  const stockByProduct = {};
  for (const items of inventories) {
    for (const item of items) {
      const productId = String(item?.product_id || '').trim();
      if (!productId) continue;
      stockByProduct[productId] = (stockByProduct[productId] || 0) + finiteQuantity(item.stock);
    }
  }
  return stockByProduct;
}

export async function loadCompanyProductStock(runtime, signal) {
  if (!runtime.company) throw new Error('Selecciona una empresa.');
  const companyId = encodeURIComponent(runtime.company);
  const nodes = await catalogRequest(runtime, `/v1/companies/${companyId}/nodes?limit=100`, {signal});
  if (!Array.isArray(nodes?.items)) throw new Error('La respuesta de nodos no tiene el formato esperado.');
  const inventories = await Promise.all(nodes.items.map(async node => {
    if (!node?.id) return [];
    const response = await catalogRequest(runtime, `/v1/companies/${companyId}/nodes/${encodeURIComponent(node.id)}/inventory?limit=200`, {signal});
    if (!Array.isArray(response?.items)) throw new Error('La respuesta de existencias no tiene el formato esperado.');
    return response.items;
  }));
  return aggregateProductStock(inventories);
}

export function productStockText(stockByProduct, productId, loaded) {
  if (!loaded) return '—';
  const quantity = stockByProduct[String(productId)] ?? 0;
  return Number(quantity).toLocaleString('es', {maximumFractionDigits: 6});
}
