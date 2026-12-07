import type { AmazonVendorState } from '../api/amazonVendorApi';
import { AMAZON_REPLACED, amazonReady } from './authorization';

export const AMAZON_VENDOR_READY = 'Listo: Amazon Vendor Central está conectado. Ya puedes seguir.';
export const AMAZON_VENDOR_UNAVAILABLE = 'Amazon Vendor Central todavía no se puede conectar desde tu cuenta. Falta que Uonify termine de prepararlo; no tienes que hacer nada. Vuelve a intentarlo más adelante.';

/** Vendor se conecta con la misma aplicación y la misma ventana que Seller. */
export function amazonVendorReady(state?: AmazonVendorState): boolean {
  return amazonReady(state);
}

/** Motivos por los que Amazon o Uonify no completan la autorización de proveedor, en llano. */
export function amazonVendorFlowError(code?: string): string {
  if (code === 'denied') return 'No has concedido el permiso de Amazon. Puedes volver a intentarlo cuando quieras.';
  if (code === 'expired' || code === 'flow_expired') return 'La autorización ha caducado. Vuelve a conectar Amazon Vendor Central para empezar de nuevo.';
  if (code === 'vendor_changed') return 'Ya tienes conectada otra cuenta de proveedor. Desconéctala aquí antes de conectar una distinta.';
  if (code === 'vendor_conflict') return 'Esa cuenta de proveedor ya está conectada a otra cuenta de Uonify. Desconéctala allí o entra en Amazon con otra cuenta de proveedor.';
  if (code === 'session_or_subscription') return 'Revisa tu sesión y tu suscripción de Uonify, y vuelve a conectar Amazon Vendor Central.';
  if (code === 'amazon_unavailable') return 'Amazon no responde ahora. Tu trabajo sigue en Uonify; vuelve a intentarlo en unos minutos.';
  if (code === 'replaced') return AMAZON_REPLACED;
  if (code === 'cancelled') return 'La conexión se ha cancelado. Puedes volver a conectar Amazon Vendor Central cuando quieras.';
  return 'No se ha completado la autorización de Amazon. Tu trabajo sigue en Uonify; puedes volver a intentarlo.';
}

const DAY = new Intl.DateTimeFormat('es-ES', { dateStyle: 'long' });

/** «7 de diciembre de 2026», o vacío si el servidor no da una fecha válida. */
export function connectedSince(connectedAt?: string): string {
  const time = Date.parse(connectedAt ?? '');
  return Number.isFinite(time) ? DAY.format(time) : '';
}
