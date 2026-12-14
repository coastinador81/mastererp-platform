import type Ionicons from '@expo/vector-icons/Ionicons';
import { orderTracking } from './order-tracking.mjs';
import { storeCopy as t } from './storefront-copy';
import { colors } from './theme';

export function orderPresentation(status: string, pickup: boolean, primary: string) {
  const tracking = orderTracking(status, pickup);
  const labels: Record<string, string> = {
    PENDING: t('Encomenda recebida', 'Pedido recibido'),
    CONFIRMED: t('Encomenda confirmada', 'Pedido confirmado'),
    PREPARING: t('Em preparação', 'En preparación'),
    READY: pickup ? t('Pronta para recolha', 'Listo para recoger') : t('Pronta para envio', 'Listo para enviar'),
    OUT_FOR_DELIVERY: t('Em distribuição', 'En reparto'),
    DELIVERED: pickup ? t('Encomenda recolhida', 'Pedido recogido') : t('Encomenda entregue', 'Pedido entregado'),
    CANCELLED: t('Encomenda cancelada', 'Pedido cancelado'),
  };
  const descriptions: Record<string, string> = {
    PENDING: t('A sua encomenda foi registada.', 'Tu pedido fue registrado.'),
    CONFIRMED: t('O estabelecimento confirmou a encomenda.', 'El establecimiento confirmó el pedido.'),
    PREPARING: t('Os seus produtos estão a ser preparados.', 'Tus productos se están preparando.'),
    READY: pickup ? t('Pode levantar a compra no estabelecimento indicado.', 'Puedes recoger la compra en el establecimiento indicado.') : t('A compra está pronta para expedição.', 'La compra está lista para salir.'),
    OUT_FOR_DELIVERY: t('A encomenda está em distribuição.', 'El pedido está en reparto.'),
    DELIVERED: pickup ? t('A compra foi recolhida na loja.', 'La compra fue recogida en tienda.') : t('A compra foi entregue.', 'La compra fue entregada.'),
    CANCELLED: t('Esta encomenda foi cancelada.', 'Este pedido fue cancelado.'),
  };
  const semanticColor = tracking.semantic === 'cancelled' ? colors.danger : tracking.semantic === 'preparing' ? '#956000' : tracking.semantic === 'positive' ? '#246B33' : primary;
  const icon: keyof typeof Ionicons.glyphMap = tracking.semantic === 'cancelled' ? 'close-circle-outline' : tracking.semantic === 'positive' ? (pickup ? 'storefront-outline' : 'checkmark-circle-outline') : tracking.semantic === 'preparing' ? 'time-outline' : 'cube-outline';
  return { tracking, labels, descriptions, color: semanticColor, icon, label: labels[tracking.status] || status };
}
