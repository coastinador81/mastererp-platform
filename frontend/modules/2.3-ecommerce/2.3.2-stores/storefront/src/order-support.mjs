/** Fixed WhatsApp origin, international phone only; never accept configured URLs. */
export function orderSupportUrl(phone, orderNumber, message) {
  if (typeof phone !== 'string' || !/^\+[1-9][0-9]{6,14}$/.test(phone)) return null;
  if (typeof orderNumber !== 'string' || !orderNumber.trim() || orderNumber.length > 120) return null;
  if (typeof message !== 'string' || !message.trim()) return null;
  return `https://wa.me/${phone.slice(1)}?text=${encodeURIComponent(`${message.trim()} ${orderNumber.trim()}.`)}`;
}
