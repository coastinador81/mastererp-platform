import Ionicons from '@expo/vector-icons/Ionicons';
import { useEffect, useState } from 'react';
import { LayoutAnimation, Platform, Pressable, StyleSheet, Switch, Text, View } from 'react-native';
import { loadPaymentMethods } from '../api';
import { signOut, startLogin } from '../auth';
import { AccountPage as Page } from '../components/AccountPage';
import { storeCopy as t } from '../storefront-copy';
import { storefrontScope } from '../config';
import { useStore } from '../store/StoreProvider';
import { colors, radii, spacing } from '../theme';
import type { CustomerPaymentMethod } from '../types';
import { useReducedMotion } from '../components/useReducedMotion';
import { useBrand } from '../brand';

type NoticePreferences = { orders: boolean; offers: boolean; account: boolean };
const noticeKey = () => `mastererp.storefront.notifications:${storefrontScope()}`;
const initialNotices = (): NoticePreferences => {
  if (typeof localStorage === 'undefined') return { orders: true, offers: false, account: true };
  try { return { orders: true, offers: false, account: true, ...JSON.parse(localStorage.getItem(noticeKey()) || '{}') }; }
  catch { return { orders: true, offers: false, account: true }; }
};

export function PaymentMethodsPage() {
  const brand=useBrand();
  const { authenticated, sessionLoading } = useStore();
  const [methods, setMethods] = useState<CustomerPaymentMethod[]>([]);
  const [status, setStatus] = useState<'loading' | 'ready' | 'error'>('loading');
  useEffect(() => {
    if (!authenticated) return;
    let active = true;
    loadPaymentMethods()
      .then(items => { if (active) { setMethods(items); setStatus('ready'); } })
      .catch(() => { if (active) setStatus('error'); });
    return () => { active = false; };
  }, [authenticated]);
  return <Page title={t("storefront.1f36caeab38c0432e05c")} subtitle={t("storefront.bc292d29393726b3a215")}>
    {sessionLoading ? <InfoCard icon="time-outline" title={t("storefront.06647139c91605e45e04")} body={t("storefront.f68d2070e6e00f2cac0d")} />
      : !authenticated ? <LoginGate body={t("storefront.7b37d1a7bc03002773f1")} />
      : status === 'loading' ? <InfoCard icon="time-outline" title={t("storefront.4b76d221931087d9dab0")} body={t("storefront.583e5b219bdc9c4c9965")} />
      : status === 'error' ? <InfoCard icon="alert-circle-outline" title={t("storefront.1e3ff361f31ca4f6dba5")} body={t("storefront.2eb3b4b00a53831e42df")} />
      : methods.length ? methods.map(item => <View key={item.method} style={styles.card}><View style={[styles.icon,{backgroundColor:brand.primarySoft}]}><Ionicons name={item.method === 'mobile' ? 'phone-portrait-outline' : 'business-outline'} size={22} color={brand.primaryDark} /></View><View style={styles.copy}><Text style={styles.cardTitle}>{item.method === 'mobile' ? 'Pago móvil' : 'Transferencia bancaria'}</Text><View style={[styles.details,{backgroundColor:colors.canvas}]}><Text style={styles.detail}>Banco: {item.bankCode}</Text><Text style={styles.detail}>Documento: {item.document}</Text>{item.phone ? <Text style={styles.detail}>Teléfono: {item.phone}</Text> : null}{item.holder ? <Text style={styles.detail}>Titular: {item.holder}</Text> : null}</View></View></View>)
      : <InfoCard icon="card-outline" title={t("storefront.22c37f51ee2a139dd0c2")} body={t("storefront.d45931707a098be856ef")} />}
    {authenticated && status === 'ready' && methods.length ? <Text style={styles.note}>Los usamos para completar tu próxima compra más rápido.</Text> : null}
  </Page>;
}

export function NotificationsPage() {
  const { authenticated, sessionLoading } = useStore();
  const [preferences, setPreferences] = useState(initialNotices);
  const change = (key: keyof NoticePreferences, value: boolean) => {
    const next = { ...preferences, [key]: value }; setPreferences(next);
    if (typeof localStorage !== 'undefined') localStorage.setItem(noticeKey(), JSON.stringify(next));
  };
  return <Page title={t("storefront.51f4912da93578e76ba8")} subtitle={t("storefront.be33d32eea7fc57755dd")}>
    {sessionLoading ? <InfoCard icon="time-outline" title={t("storefront.06647139c91605e45e04")} body={t("storefront.d8a7e479815be0939a0f")} /> : !authenticated ? <LoginGate body={t("storefront.7acef4a2928f8985de07")} /> : <><Toggle label={t("storefront.ca594594cd480190c206")} detail={t("storefront.1be765b96db871404c7c")} value={preferences.orders} onChange={value => change('orders', value)} />
    <Toggle label={t("storefront.673343593592738d7a5f")} detail={t("storefront.b8d204878e2020c6c151")} value={preferences.offers} onChange={value => change('offers', value)} />
    <Toggle label={t("storefront.566a5ab612edf39e2001")} detail={t("storefront.f91b8fcb9b0778fad4d8")} value={preferences.account} onChange={value => change('account', value)} />
    <Text style={styles.note}>Estas preferencias se conservan en este dispositivo. El envío desde backend se habilitará cuando exista su contrato de notificaciones.</Text></>}
  </Page>;
}

export function SecurityPage() {
  const { authenticated, sessionLoading } = useStore();
  const brand=useBrand();
  return <Page title={t("storefront.e5d3cbc31f6c4fa17757")} subtitle={t("storefront.d12e71e90e9605e0af90")}>
    {sessionLoading ? <InfoCard icon="time-outline" title={t("storefront.06647139c91605e45e04")} body={t("storefront.57d1768d46ba62a52634")} /> : <><InfoCard icon="shield-checkmark-outline" title={authenticated ? t("storefront.7b9bac4c153d489c50e9") : t("storefront.3e9a34eebc3e5b99415e")} body={t("storefront.2f679f8ca212e77edbe2")} />
    {authenticated ? <Pressable style={styles.dangerButton} onPress={signOut}><Ionicons name="log-out-outline" size={20} color={colors.danger} /><Text style={styles.dangerText}>{t("storefront.375d9f3e067fcc1f08ec")}</Text></Pressable> : <Pressable style={[styles.primary,{backgroundColor:brand.primary}]} onPress={() => void startLogin()}><Text style={[styles.primaryText,{color:brand.onPrimary}]}>{t("storefront.1d886116b199f1ff292f")}</Text></Pressable>}</>}
  </Page>;
}

export function PrivacyPage() {
  return <Page title={t("storefront.4fd3825b9276ad71032f")} subtitle={t("storefront.d110dc869d39381e963c")}>
    <InfoCard icon="person-outline" title={t("storefront.02930c1d2cbb548569d9")} body={t("storefront.45834cb1364e52c5c7cd")} />
    <InfoCard icon="location-outline" title={t("storefront.d9530f7d260a3232a9f0")} body={t("storefront.5f1330b163a06794a4cd")} />
    <InfoCard icon="bag-handle-outline" title={t("storefront.46b1b1c4ff9b7846e6e6")} body={t("storefront.c46d8a49dc664e0a1778")} />
    <InfoCard icon="card-outline" title={t("storefront.1f36caeab38c0432e05c")} body={t("storefront.25973daae579d61f5dd3")} />
    <Text style={styles.note}>Esta pantalla describe el comportamiento actual; no sustituye los términos legales que publique el responsable de la tienda.</Text>
  </Page>;
}

export function HelpPage() {
  const brand = useBrand();
  return <Page title={t("storefront.13bdb3b0e634f9d74cdf")} subtitle={t("storefront.1819de7da82e9717e43b")}>
    <View style={styles.card}><View style={[styles.icon,{backgroundColor:brand.primarySoft}]}><Ionicons name="headset-outline" size={23} color={brand.primary}/></View><View style={styles.copy}><Text style={styles.cardTitle}>{t("storefront.383d6373b0e1b18614e7")}</Text><Text style={styles.body}>{t("storefront.105078de44f7570f221a")}</Text></View></View>
    <Faq icon="cart-outline" title={t("storefront.4a86842d0055d80897bf")} body={t("storefront.92ead1d4ec51625c6e61")}/>
    <Faq icon="receipt-outline" title={t("storefront.36e4d8e9508c32cd15d3")} body={t("storefront.22373112c75759c726f8")}/>
    <Faq icon="location-outline" title={t("storefront.b5bb162752c8ec26d9b2")} body={t("storefront.de255b09dd872dbe7a8f")}/>
    <Text style={styles.note}>{t("storefront.ab66f2288396f2edc9d1")}</Text>
  </Page>;
}

function Toggle({ label, detail, value, onChange }: { label: string; detail: string; value: boolean; onChange: (value: boolean) => void }) { const brand=useBrand();return <View style={styles.card}><View style={styles.copy}><Text style={styles.cardTitle}>{label}</Text><Text style={styles.body}>{detail}</Text></View><Switch accessibilityLabel={label} value={value} onValueChange={onChange} trackColor={{ false: colors.line, true: brand.primary }} thumbColor={colors.surface} /></View>; }
function InfoCard({ icon, title, body }: { icon: keyof typeof Ionicons.glyphMap; title: string; body: string }) { const brand=useBrand();return <View style={styles.card}><View style={[styles.icon,{backgroundColor:brand.primarySoft}]}><Ionicons name={icon} size={22} color={brand.primaryDark} /></View><View style={styles.copy}><Text style={styles.cardTitle}>{title}</Text><Text style={styles.body}>{body}</Text></View></View>; }
function LoginGate({ body }: { body: string }) { const brand=useBrand();return <View style={styles.gate}><View style={[styles.gateIcon,{backgroundColor:brand.primarySoft}]}><Ionicons name="lock-closed-outline" size={25} color={brand.primaryDark} /></View><Text style={styles.gateTitle}>{t("storefront.91b49db53b5241c0cb2d")}</Text><Text style={styles.gateBody}>{body}</Text><Pressable style={[styles.primary,{backgroundColor:brand.primary}]} onPress={() => void startLogin()}><Text style={[styles.primaryText,{color:brand.onPrimary}]}>{t("storefront.1d886116b199f1ff292f")}</Text></Pressable></View>; }
function Faq({ icon, title, body }: { icon: keyof typeof Ionicons.glyphMap; title: string; body: string }) {
  const [open, setOpen] = useState(false);
  const brand = useBrand();
  const reducedMotion = useReducedMotion();
  return <View style={styles.faq}>
    <Pressable nativeID={`storefront-help-question-${icon}`} style={styles.faqHead} accessibilityRole="button" accessibilityState={{ expanded: open }} onPress={() => {
      if (Platform.OS !== 'web' && !reducedMotion) LayoutAnimation.configureNext({ duration: 220, update: { type: 'easeInEaseOut' } });
      setOpen(value => !value);
    }}>
      <View style={[styles.icon,{backgroundColor:brand.primarySoft}]}><Ionicons name={icon} size={21} color={brand.primary}/></View>
      <Text style={[styles.faqTitle,{color:brand.primary}]}>{title}</Text>
      <Ionicons name={open ? 'chevron-up' : 'chevron-down'} size={18} color={brand.primary}/>
    </Pressable>
    <View nativeID={`storefront-help-answer-${icon}-${open ? 'open' : 'closed'}`} accessibilityElementsHidden={!open} importantForAccessibility={open ? 'auto' : 'no-hide-descendants'} style={Platform.OS !== 'web' && !open ? { display: 'none' } : undefined}>
      <View style={styles.faqClip}><Text style={styles.faqBody}>{body}</Text></View>
    </View>
  </View>;
}

const styles = StyleSheet.create({
  card: { minHeight: 80, flexDirection: 'row', alignItems: 'flex-start', gap: 12, padding: 16, borderRadius: 18, backgroundColor: colors.surface }, icon: { width: 40, height: 40, alignItems: 'center', justifyContent: 'center', borderRadius: 14, backgroundColor: colors.primarySoft }, copy: { flex: 1, minWidth: 0 }, cardTitle: { color: colors.ink, fontSize: 14, lineHeight: 20, fontWeight: '700' }, body: { marginTop: 4, color: colors.muted, fontSize: 13, lineHeight: 20 }, details: { gap: 3, marginTop: spacing.sm, padding: spacing.sm, borderRadius: radii.sm, backgroundColor: colors.primarySoft }, detail: { color: colors.text, fontSize: 12, lineHeight: 19 }, note: { color: colors.muted, fontSize: 13, lineHeight: 20, textAlign: 'left', paddingHorizontal: 4 }, primary: { minHeight: 50, alignItems: 'center', justifyContent: 'center', borderRadius: radii.md, backgroundColor: colors.primary }, primaryText: { color: colors.surface, fontWeight: '900' }, dangerButton: { minHeight: 50, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, borderWidth: 1, borderColor: colors.line, borderRadius: radii.md, backgroundColor: colors.surface }, dangerText: { color: colors.danger, fontWeight: '900' }, gate: { alignItems: 'center', padding: spacing.xl, borderRadius: radii.lg, backgroundColor: colors.surface }, gateIcon: { width: 58, height: 58, alignItems: 'center', justifyContent: 'center', borderRadius: 18, backgroundColor: colors.primarySoft }, gateTitle: { marginTop: spacing.md, color: colors.ink, fontSize: 19, fontWeight: '900', textAlign: 'center' }, gateBody: { marginTop: spacing.sm, color: colors.muted, fontSize: 12, lineHeight: 19, textAlign: 'center' }, faq: { padding: spacing.md, borderRadius: 18, backgroundColor: colors.surface }, faqHead: { minHeight: 44, flexDirection: 'row', alignItems: 'center', gap: spacing.md }, faqTitle: { flex: 1, color: colors.ink, fontSize: 14, lineHeight: 20, fontWeight: '700' }, faqClip: { minHeight: 0, overflow: 'hidden' }, faqBody: { paddingTop: 12, paddingLeft: 4, paddingRight: 4, color: colors.muted, fontSize: 13, lineHeight: 21 },
});
