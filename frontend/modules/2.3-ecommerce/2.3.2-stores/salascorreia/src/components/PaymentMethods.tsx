import Ionicons from '@expo/vector-icons/Ionicons';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { colors } from '../theme';
import type { PaymentMethod, StoreConfiguration } from '../types';
import { storeCopy as t } from '../storefront-copy';
import { useBrand } from '../brand';

type Props = {
  configuration?: StoreConfiguration;
  method?: PaymentMethod;
  onMethod: (method: PaymentMethod) => void;
  excludedMethods?:readonly PaymentMethod[];
};

type Option = { id: PaymentMethod; title: string; hint: string; icon: keyof typeof Ionicons.glyphMap };
const BUILT_IN: Option[] = [
  { id: 'paypal', title: 'PayPal', hint: t("storefront.770ef6b8a1bfaeab82e4"), icon: 'wallet-outline' },
  { id: 'stripe', title: t("storefront.c11065ccb04d646b5a15"), hint: t("storefront.abe77be76765ce3a32cf"), icon: 'card-outline' },
  { id: 'mobile', title: t("storefront.10cb1d0f331c3d496b51"), hint: t("storefront.30789b752de4ee1d350d"), icon: 'phone-portrait-outline' },
  { id: 'cash', title: t("storefront.2f38e3a404f56e23ecc8"), hint: t("storefront.42092c705b1826ae8cb5"), icon: 'cash-outline' },
  { id: 'pos', title: t("storefront.a6f4873efb5defee6429"), hint: t("storefront.7506d06b68732b5e8738"), icon: 'card-outline' },
  { id: 'transfer', title: t("storefront.80ab7db935a513329be9"), hint: t("storefront.4874086bdac76ffb8336"), icon: 'business-outline' },
];

const customMethods = (configuration?: StoreConfiguration) => (configuration?.paymentDetails?.customMethods || []).filter(item => item.enabled && item.name?.trim() && item.instructions?.trim());
const customFor = (method: PaymentMethod, configuration?: StoreConfiguration) => method.startsWith('custom:') ? customMethods(configuration).find(item => `custom:${item.id}` === method) : undefined;

export function paymentLabel(method: PaymentMethod, configuration?: StoreConfiguration) {
  if (method === 'mobile' && configuration?.paymentDetails?.mobilePayment?.name) return configuration.paymentDetails.mobilePayment.name;
  return customFor(method, configuration)?.name || BUILT_IN.find(option => option.id === method)?.title || t("storefront.d480eadcdc405eb6dacb");
}

function recipientFor(method: PaymentMethod, configuration?: StoreConfiguration) {
  if (method === 'mobile') return configuration?.paymentDetails?.mobilePayment;
  if (method === 'transfer') return configuration?.paymentDetails?.bankTransfer;
  return null;
}

export function paymentMethodConfigured(method: PaymentMethod, configuration?: StoreConfiguration) {
  if (method === 'paypal') return configuration?.paymentProviders?.paypal?.enabled === true && configuration.paymentProviders.paypal.methods?.paypal === true;
  if (method === 'stripe') return configuration?.paymentProviders?.stripe?.enabled === true;
  const flags = configuration?.payments;
  if (method === 'cash') return flags?.efectivo !== false && flags?.['al-recibir'] !== false;
  if (method === 'pos') return flags?.['punto-venta-entrega'] === true;
  if (method === 'mobile') return flags?.['pago-movil'] === true && Boolean(recipientFor(method, configuration));
  if (method === 'transfer') return flags?.transferencia === true && Boolean(recipientFor(method, configuration));
  return Boolean(customFor(method, configuration));
}

export function PaymentMethods({ configuration, method, onMethod, excludedMethods=[] }: Props) {
  const brand=useBrand();
  const options = [...BUILT_IN, ...customMethods(configuration).map((item): Option => ({ id: `custom:${item.id}`, title: item.name.trim(), hint: t("storefront.802b54e61ff1a01ec38c"), icon: 'wallet-outline' }))]
    .filter(option => !excludedMethods.includes(option.id) && paymentMethodConfigured(option.id, configuration))
    .map(option => ({...option, title: paymentLabel(option.id, configuration)}));
  return <View style={styles.wrap}>
    {options.map(option => {
      const selected = method === option.id;
      return <Pressable key={option.id} accessibilityRole="radio" accessibilityState={{ checked: selected }} onPress={() => onMethod(option.id)} style={[styles.option,selected&&{borderColor:brand.primary,backgroundColor:brand.primarySoft}]}>
        <View style={[styles.icon,selected&&{backgroundColor:brand.primarySoft}]}><Ionicons name={option.icon} size={22} color={selected ? brand.primaryDark : colors.muted} /></View>
        <View style={styles.copy}><Text style={styles.title}>{option.title}</Text><Text style={styles.hint}>{option.hint}</Text></View>
        <Ionicons name={selected ? 'radio-button-on' : 'radio-button-off'} size={22} color={selected ? brand.primary : colors.muted} />
      </Pressable>;
    })}
  </View>;
}

const styles = StyleSheet.create({
  wrap: { gap: 10 }, option: { minHeight: 76, flexDirection: 'row', alignItems: 'center', gap: 12, padding: 12, borderWidth: 1, borderColor: '#E5E7EB', borderRadius: 16, backgroundColor: colors.surface }, selected: { borderColor: colors.primary, backgroundColor: '#F7F8FA' }, icon: { width: 42, height: 42, alignItems: 'center', justifyContent: 'center', borderRadius: 13, backgroundColor: '#F7F8FA' }, iconSelected: { backgroundColor: '#FFC928' }, copy: { flex: 1 }, title: { color: colors.ink, fontSize: 13, fontWeight: '900' }, hint: { marginTop: 3, color: colors.muted, fontSize: 10 },
});
