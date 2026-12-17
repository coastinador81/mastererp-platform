export function addressOptionTitle(address) {
  const label = String(address?.label || '').trim();
  if (label) return address?.default ? `${label} · Principal` : label;
  return address?.default ? 'Dirección principal' : 'Dirección guardada';
}
