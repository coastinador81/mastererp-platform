const text = value => typeof value === 'string' ? value.trim() : '';
const row = (key, value) => value ? [{ key, value }] : [];

/** Explicit public presentation fields only; no costs, supplier data or inferred expiry. */
export function collectProductInformation(product, variant, categoryName) {
  const attributes = product.attributes || {};
  const information = attributes.product_information || {};
  const unit = variant || attributes._catalog?.original_presentation;
  const details = [
    ...row('brand', text(product.brand_ref)),
    ...row('category', text(categoryName)),
    ...row('reference', text(variant ? variant.sku : unit?.sku) || (!variant ? text(attributes.sku) : '')),
    ...row('barcode', text(variant ? variant.barcode : attributes.barcode)),
  ];
  const packaging = ['box', 'bulto', 'paquete'].includes(attributes.packaging_unit) ? attributes.packaging_unit : '';
  const storage = ['dry', 'refrigerated', 'frozen', 'delicate'].includes(attributes.storage_type) ? attributes.storage_type : '';
  const factor = attributes.packaging_factor;
  // A product-level conversion must not be presented as the selected variant's box size.
  const units = !variant && packaging === 'box' && attributes.sale_unit === 'unit'
    && typeof factor === 'number' && Number.isSafeInteger(factor) && factor > 0 ? String(factor) : '';
  const logistics = [...row('packaging', packaging), ...row('unitsPerBox', units), ...row('storage', storage),
    ...row('itf', !variant ? text(information.itf) : ''), ...row('logistics', text(information.logistics))];
  details.push(...row('details', text(information.details)));
  const nutrition = ['ingredients','allergens','nutrition'].flatMap(key=>row(key,text(information[key])));
  const documents = safeDocumentUrl(information.technical_sheet_url)
    ? [{key:'technicalSheet',value:'Ver ficha técnica',href:information.technical_sheet_url}] : [];
  const quick = [...row('format', text(unit?.net_content)), ...row('unitsPerBox', units),
    ...row('brand', text(product.brand_ref)), ...row('category', text(categoryName))].slice(0, 4);
  return { details, logistics, quick, nutrition, documents };
}

export function safeDocumentUrl(value) {
  if(typeof value !== 'string' || /[\s\\]/.test(value))return false;
  try { const url=new URL(value);return url.protocol==='https:' && Boolean(url.hostname) && !url.username && !url.password; }
  catch { return false; }
}
