import Ionicons from '@expo/vector-icons/Ionicons';
import { useState } from 'react';
import { Platform, Pressable, StyleSheet, Text, View } from 'react-native';
import { CopyOrderNumber } from './CopyOrderNumber';
import { useBrand } from '../brand';
import { orderTracking } from '../order-tracking.mjs';
import { isPortugueseStore, storeCopy as t } from '../storefront-copy';
import { colors } from '../theme';
import type { CustomerOrder } from '../types';

type Props = { order: CustomerOrder; pickup: boolean };

export function OrderTracking({ order, pickup }: Props) {
  const brand = useBrand();
  const [open, setOpen] = useState(true);
  const tracking = orderTracking(order.status, pickup);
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
  const semanticColor = tracking.semantic === 'cancelled' ? colors.danger : tracking.semantic === 'preparing' ? '#956000' : tracking.semantic === 'positive' ? '#246B33' : brand.primary;
  const icon: keyof typeof Ionicons.glyphMap = tracking.semantic === 'cancelled' ? 'close-circle-outline' : tracking.semantic === 'positive' ? (pickup ? 'storefront-outline' : 'checkmark-circle-outline') : tracking.semantic === 'preparing' ? 'time-outline' : 'cube-outline';
  const date = (value?: string) => {
    if (!value || Number.isNaN(new Date(value).getTime())) return '';
    return new Intl.DateTimeFormat(isPortugueseStore ? 'pt-PT' : 'es-VE', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value));
  };
  return <View style={styles.root}>
    <View style={[styles.hero, { backgroundColor: brand.primary }]}>
      <View style={styles.referenceRow}><Text style={[styles.reference, { color: brand.onPrimary }]}>{order.number}</Text><CopyOrderNumber value={order.number} color={brand.onPrimary} /></View>
      <Text accessibilityRole="header" style={[styles.status, { color: brand.onPrimary }]}>{labels[tracking.status] || order.status}</Text>
      <Text style={[styles.description, { color: brand.onPrimary }]}>{descriptions[tracking.status] || t('Consulta o estado disponível desta encomenda.', 'Consulta el estado disponible de este pedido.')}</Text>
      {tracking.progress !== null && <>
        <View nativeID="storefront-order-progress" accessibilityRole="progressbar" accessibilityLabel={t('Progresso da encomenda', 'Progreso del pedido')} accessibilityValue={{ min: 0, max: tracking.stages.length, now: tracking.index + 1 }} style={styles.bar}>
          {tracking.stages.map((stage, index) => <View key={stage} style={[styles.segment, { backgroundColor: index <= tracking.index ? '#B9E896' : '#ffffff40' }]} />)}
        </View>
        <Text style={[styles.reference, { color: brand.onPrimary }]}>{t('Etapa', 'Etapa')} {tracking.index + 1}/{tracking.stages.length}</Text>
      </>}
      {date(order.created_at) ? <Text style={[styles.reference, { color: brand.onPrimary }]}>{t('Criada', 'Creado')}: {date(order.created_at)}</Text> : null}
      {order.updated_at && order.updated_at !== order.created_at && date(order.updated_at) ? <Text style={[styles.reference, { color: brand.onPrimary }]}>{t('Última atualização', 'Última actualización')}: {date(order.updated_at)}</Text> : null}
    </View>
    {tracking.index >= 0 && <View style={styles.timelineCard}>
      <Pressable style={styles.toggle} accessibilityRole="button" accessibilityState={{ expanded: open }} onPress={() => setOpen(value => !value)}>
        <Text style={[styles.timelineTitle, { color: brand.primary }]}>{t('Acompanhar encomenda', 'Seguir pedido')}</Text><Ionicons name={open ? 'chevron-up' : 'chevron-down'} size={18} color={brand.primary} />
      </Pressable>
      <View nativeID={open ? "storefront-order-timeline-collapse" : "storefront-order-timeline-collapsed"} accessibilityElementsHidden={!open} importantForAccessibility={open ? 'auto' : 'no-hide-descendants'} style={Platform.OS !== 'web' && !open ? { display: 'none' } : undefined}><View style={styles.timelineClip}><View style={styles.timeline}>{tracking.stages.map((stage, index) => {
        const current = index === tracking.index;
        const past = index < tracking.index;
        return <View key={stage} style={styles.step}>
          {index < tracking.stages.length - 1 && <View style={styles.connector} />}
          <View style={[styles.dot, { backgroundColor: current ? semanticColor : past ? brand.primary : colors.canvas }]}><Ionicons name={past ? 'checkmark' : current ? icon : 'ellipse-outline'} size={17} color={current ? (tracking.semantic === 'normal' ? brand.onPrimary : '#fff') : past ? brand.onPrimary : colors.muted} /></View>
          <View style={styles.stepCopy}><Text style={[styles.stepLabel, { color: current ? semanticColor : past ? brand.primary : colors.muted }]}>{labels[stage]}</Text>
            {current && <Text style={styles.stepDescription}>{descriptions[stage]}</Text>}
          </View>
        </View>;
      })}</View></View></View>
    </View>}
  </View>;
}
const styles = StyleSheet.create({
  root: { gap: 12 }, hero: { borderRadius: 20, padding: 16, gap: 10 },
  referenceRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', gap: 12 },
  reference: { fontSize: 11, lineHeight: 17 }, status: { fontSize: 21, lineHeight: 28, fontWeight: '800' }, description: { fontSize: 13, lineHeight: 20 },
  bar: { flexDirection: 'row', gap: 4 }, segment: { height: 5, flex: 1, borderRadius: 3 },
  timelineCard: { padding: 14, borderRadius: 18, backgroundColor: colors.surface },
  toggle: { minHeight: 44, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 }, timelineTitle: { fontSize: 16, fontWeight: '800' },
  timelineClip: { minHeight: 0, overflow: 'hidden' },
  timeline: { gap: 0 }, step: { position: 'relative', minHeight: 54, flexDirection: 'row', alignItems: 'flex-start', gap: 12, paddingTop: 7, paddingBottom: 12 },
  connector: { position: 'absolute', left: 14, top: 33, bottom: -7, width: 2, backgroundColor: colors.line },
  dot: { width: 30, height: 30, borderRadius: 15, alignItems: 'center', justifyContent: 'center' }, stepCopy: { flex: 1, paddingTop: 4, gap: 4 },
  stepLabel: { fontSize: 13, fontWeight: '800', lineHeight: 19 }, stepDescription: { color: colors.muted, fontSize: 12, lineHeight: 18 },
});
