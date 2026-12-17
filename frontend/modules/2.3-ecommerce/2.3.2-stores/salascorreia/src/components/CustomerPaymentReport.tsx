import { useRef, useState } from 'react';
import { Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { reportOrderPayment } from '../api';
import type { CustomerOrder } from '../types';
import { useBrand } from '../brand';
import { storeCopy as t } from '../storefront-copy';

export function CustomerPaymentReport({ order, onSaved }: { order: CustomerOrder; onSaved: (order: CustomerOrder) => void }) {
  const brand = useBrand();
  const [open, setOpen] = useState(false), [reference, setReference] = useState(''), [bank, setBank] = useState('');
  const [saving, setSaving] = useState(false), [error, setError] = useState('');
  const lock = useRef(false);
  const request = useRef<{ fingerprint: string; key: string } | null>(null);
  const payment = order.payment || {};
  const manual = ['transfer', 'bank_transfer', 'mobile', 'mobile_payment', 'custom'].includes(String(payment.method));
  if (!manual || order.status !== 'PENDING' || !['PENDING_PAYMENT', 'PENDING_VERIFICATION'].includes(String(payment.status))) return null;
  if (payment.reference) return <View style={styles.card}><Text style={styles.title}>{t('storefront.report.review')}</Text><Text selectable>{t('storefront.report.reference')}: {String(payment.reference)}</Text>{payment.customerBank ? <Text selectable>{t('storefront.report.bank')}: {String(payment.customerBank)}</Text> : null}</View>;
  const save = async () => {
    if (lock.current) return;
    if (!reference.trim() || reference.trim().length > 80 || !order.version) { setError(t('storefront.report.invalid')); return; }
    lock.current = true; setSaving(true); setError('');
    const fingerprint = JSON.stringify([order.id, order.version, reference.trim(), bank.trim()]);
    if (request.current?.fingerprint !== fingerprint) request.current = { fingerprint, key: `payment-report-${Date.now()}-${Math.random().toString(36).slice(2)}` };
    try { onSaved(await reportOrderPayment(order.id, order.version, reference.trim(), bank.trim(), request.current.key)); setOpen(false); }
    catch { setError(t('storefront.report.error')); }
    finally { lock.current = false; setSaving(false); }
  };
  return <View style={styles.card}>
    <Text style={styles.title}>{t('storefront.report.waiting')}</Text>
    <Text>{t('storefront.report.hint')}</Text>
    {!open ? <Pressable accessibilityRole="button" onPress={() => setOpen(true)} style={[styles.button, { backgroundColor: brand.primary }]}><Text style={{ color: brand.onPrimary }}>{t('storefront.report.action')}</Text></Pressable> : <>
      <Text>{t('storefront.report.reference')}</Text><TextInput accessibilityLabel={t('storefront.report.reference')} value={reference} onChangeText={setReference} maxLength={80} editable={!saving} style={styles.input} />
      <Text>{t('storefront.report.bank')}</Text><TextInput accessibilityLabel={t('storefront.report.bank')} value={bank} onChangeText={setBank} maxLength={120} editable={!saving} style={styles.input} />
      {error ? <Text accessibilityLiveRegion="polite" style={{ color: '#b42318' }}>{error}</Text> : null}
      <Pressable accessibilityRole="button" disabled={saving || !reference.trim() || !order.version} onPress={() => void save()} style={[styles.button, { backgroundColor: brand.primary, opacity: saving || !order.version ? 0.6 : 1 }]}><Text style={{ color: brand.onPrimary }}>{t(saving ? 'storefront.report.saving' : 'storefront.report.action')}</Text></Pressable>
      <Pressable accessibilityRole="button" disabled={saving} onPress={() => setOpen(false)} style={styles.button}><Text>{t('storefront.report.cancel')}</Text></Pressable>
    </>}
  </View>;
}
const styles = StyleSheet.create({ card: { width: '100%', padding: 20, borderRadius: 16, backgroundColor: '#fff', borderWidth: 1, borderColor: '#e4e7ec', gap: 12 }, title: { fontSize: 16, fontWeight: '700' }, input: { minHeight: 48, borderWidth: 1, borderColor: '#d0d5dd', borderRadius: 10, paddingHorizontal: 12 }, button: { minHeight: 44, paddingHorizontal: 18, borderRadius: 10, alignItems: 'center', justifyContent: 'center' } });
