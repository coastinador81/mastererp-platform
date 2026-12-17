import { CustomerPaymentReport } from './CustomerPaymentReport';
import type { CustomerOrder } from '../types';
import { useSalasDesktop } from '../useSalasDesktop';
import Ionicons from '@expo/vector-icons/Ionicons';
import { useEffect, useState } from 'react';
import { loadOrder } from '../api';
import { useRouter } from 'expo-router';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { useBrand } from '../brand';
import { formatStoreMoney } from '../money';
import { storeCopy as t, storeLocale } from '../storefront-copy';
import { colors } from '../theme';
import { AnimatedCheck } from './AnimatedCheck';
import { CopyOrderNumber } from './CopyOrderNumber';

type Props = { id: string; number: string; total?: number; currency?: string; paid: boolean; payment: string; verification?: boolean; awaitingTransfer?: boolean };

export function OrderSuccess({ id, number, total, currency, paid, payment, verification, awaitingTransfer }: Props) {
  const router = useRouter(), brand = useBrand();
  const desktop = useSalasDesktop();
  const [order, setOrder] = useState<CustomerOrder | null>(null);
  useEffect(() => { if (paid) return; let active = true; void loadOrder(id).then(value => { if (active) setOrder(value); }).catch(() => undefined); return () => { active = false; }; }, [id, paid]);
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
  return <View style={[styles.page, desktop && styles.desktopPage]}>
    {paid ? <AnimatedCheck /> : <View style={styles.received}><Ionicons name="receipt-outline" size={42} color={brand.primary}/></View>}
    <Text accessibilityRole="header" style={[styles.title, desktop && styles.desktopTitle, { color: brand.primary }]}>{paid ? t("storefront.692f5bc03532a784b270") : t("storefront.3ee44e9d09f922ae6043")}</Text>
    <Text accessibilityLiveRegion="polite" style={[styles.copy, desktop && styles.desktopCopy]}>{paid ? t("storefront.c1cad21bd4bdabfc2cbc") : awaitingTransfer && !order?.payment?.reference ? t('storefront.report.waiting') : order?.payment?.format === 'bank-transfer-v2' ? t(order.payment.reference ? 'storefront.report.review' : 'storefront.report.waiting') : verification ? t("storefront.fa81f2b62c23474db5af") : t("storefront.115fa20bf6e431a6dc7a")}</Text>
    <View style={[styles.summary, desktop && styles.desktopSummary]}>
      <View style={styles.row}><View style={styles.flex}><Text style={styles.label}>{t("storefront.0d752aea0490e6a9ea6c")}</Text><Text selectable style={[styles.value, { color: brand.primary }]}>{number}</Text></View><CopyOrderNumber value={number} /></View>
      {typeof displayedTotal === 'number' && Number.isFinite(displayedTotal) && displayedCurrency && <View style={styles.row}><Text style={styles.label}>{t("storefront.30d9080fe19e9e70ec95")}</Text><Text style={[styles.value, { color: brand.primary }]}>{formatStoreMoney(displayedTotal, displayedCurrency, storeLocale())}</Text></View>}
      <View style={styles.row}><Text style={styles.label}>{t("storefront.cd534c1948b25306732b")}</Text><Text style={styles.payment}>{payment}</Text></View>
    </View>
    <Pressable accessibilityRole="link" style={[styles.primary, desktop && styles.desktopPrimary, { backgroundColor: brand.primary }]} onPress={() => router.replace({ pathname: '/order/[id]', params: { id } })}><Ionicons name="cube-outline" size={18} color={brand.onPrimary} /><Text style={[styles.primaryText, { color: brand.onPrimary }]}>{t("storefront.077beaf98f7f71358d7f")}</Text><Ionicons name="arrow-forward" size={18} color={brand.onPrimary} /></Pressable>
    {order && <CustomerPaymentReport order={order} onSaved={setOrder} />}
    <Pressable accessibilityRole="link" style={styles.secondary} onPress={() => router.replace('/catalog')}><Text style={{ color: brand.primary, fontWeight: '700' }}>{t("storefront.5a9719937cff2ce81d16")}</Text></Pressable>
  </View>;
}
const styles = StyleSheet.create({
  desktopPage: { width: '100%', maxWidth: 600, alignSelf: 'center', paddingTop: 42, paddingBottom: 48, gap: 20 },
  desktopTitle: { fontSize: 28, lineHeight: 36 },
  desktopCopy: { maxWidth: 480, fontSize: 15, lineHeight: 23 },
  desktopSummary: { padding: 24, gap: 24, borderWidth: 1, borderColor: colors.line },
  desktopPrimary: { width: '100%', maxWidth: 380, minHeight: 50, paddingHorizontal: 18 },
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
