import Ionicons from '@expo/vector-icons/Ionicons';
import { useEffect, useState } from 'react';
import { loadOrder } from '../api';
import { useRouter } from 'expo-router';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { useBrand } from '../brand';
import { formatStoreMoney } from '../money';
import { isPortugueseStore, storeCopy as t } from '../storefront-copy';
import { colors } from '../theme';
import { AnimatedCheck } from './AnimatedCheck';
import { CopyOrderNumber } from './CopyOrderNumber';

type Props = { id: string; number: string; total?: number; currency?: string; paid: boolean; payment: string; verification?: boolean };

export function OrderSuccess({ id, number, total, currency, paid, payment, verification }: Props) {
  const router = useRouter(), brand = useBrand();
  const [confirmedAmount, setConfirmedAmount] = useState<{ total: number; currency: string }>();
  useEffect(() => {
    if (!paid || typeof total === 'number') return;
    let active = true;
    void loadOrder(id).then(order => {
      if (active && Number.isFinite(Number(order.total)) && /^[A-Z]{3}$/.test(order.currency)) setConfirmedAmount({ total: Number(order.total), currency: order.currency });
    }).catch(() => undefined);
    return () => { active = false; };
  }, [id, paid, total]);
  const displayedTotal = total ?? confirmedAmount?.total;
  const displayedCurrency = currency ?? confirmedAmount?.currency;
  return <View style={styles.page}>
    {paid ? <AnimatedCheck /> : <View style={styles.received}><Ionicons name="receipt-outline" size={42} color={brand.primary}/></View>}
    <Text accessibilityRole="header" style={[styles.title, { color: brand.primary }]}>{paid ? t('Pagamento confirmado!', '¡Pago confirmado!') : t('Encomenda recebida!', '¡Pedido recibido!')}</Text>
    <Text accessibilityLiveRegion="polite" style={styles.copy}>{paid ? t('O servidor confirmou o pagamento da sua encomenda.', 'El servidor confirmó el pago de tu pedido.') : verification ? t('Recebemos a encomenda. O pagamento aguarda validação.', 'Recibimos el pedido. El pago está pendiente de validación.') : t('Recebemos a encomenda. O pagamento será efetuado na entrega ou recolha.', 'Recibimos el pedido. El pago se realizará al entregar o recoger.')}</Text>
    <View style={styles.summary}>
      <View style={styles.row}><View style={styles.flex}><Text style={styles.label}>{t('Número da encomenda', 'Número de pedido')}</Text><Text selectable style={[styles.value, { color: brand.primary }]}>{number}</Text></View><CopyOrderNumber value={number} /></View>
      {typeof displayedTotal === 'number' && Number.isFinite(displayedTotal) && displayedCurrency && <View style={styles.row}><Text style={styles.label}>{t('Total da encomenda', 'Total del pedido')}</Text><Text style={[styles.value, { color: brand.primary }]}>{formatStoreMoney(displayedTotal, displayedCurrency, isPortugueseStore ? 'pt-PT' : 'es-VE')}</Text></View>}
      <View style={styles.row}><Text style={styles.label}>{t('Pagamento', 'Pago')}</Text><Text style={styles.payment}>{payment}</Text></View>
    </View>
    <Pressable accessibilityRole="link" style={[styles.primary, { backgroundColor: brand.primary }]} onPress={() => router.replace({ pathname: '/order/[id]', params: { id } })}><Ionicons name="cube-outline" size={18} color={brand.onPrimary} /><Text style={[styles.primaryText, { color: brand.onPrimary }]}>{t('Acompanhar encomenda', 'Seguir pedido')}</Text><Ionicons name="arrow-forward" size={18} color={brand.onPrimary} /></Pressable>
    <Pressable accessibilityRole="link" style={styles.secondary} onPress={() => router.replace('/catalog')}><Text style={{ color: brand.primary, fontWeight: '700' }}>{t('Continuar a comprar', 'Seguir comprando')}</Text></Pressable>
  </View>;
}
const styles = StyleSheet.create({
  received: { width: 80, height: 80, borderRadius: 24, backgroundColor: colors.canvas, alignItems: 'center', justifyContent: 'center' },
  page: { paddingTop: 24, paddingBottom: 20, gap: 16, alignItems: 'center' },
  title: { fontSize: 24, lineHeight: 31, fontWeight: '800', textAlign: 'center' },
  copy: { fontSize: 13, lineHeight: 20, color: colors.muted, textAlign: 'center' },
  summary: { width: '100%', padding: 14, borderRadius: 18, backgroundColor: colors.surface, gap: 16 },
  row: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', gap: 12 },
  flex: { flex: 1 }, label: { color: colors.muted, fontSize: 12 }, value: { marginTop: 4, fontSize: 14, fontWeight: '800' },
  payment: { flex: 1, fontSize: 12, textAlign: 'right', fontWeight: '700', color: colors.ink },
  primary: { width: '100%', minHeight: 48, borderRadius: 12, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8 },
  primaryText: { fontSize: 13, fontWeight: '800' }, secondary: { minHeight: 44, alignItems: 'center', justifyContent: 'center' },
});
