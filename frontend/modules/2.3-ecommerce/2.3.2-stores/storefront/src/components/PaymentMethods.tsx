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
};

type Option = { id: PaymentMethod; title: string; hint: string; icon: keyof typeof Ionicons.glyphMap };
const BUILT_IN: Option[] = [
  { id: 'paypal', title: 'PayPal', hint: t('Continua no PayPal para autorizar o pagamento.', 'Continúa en PayPal para autorizar tu pago.'), icon: 'wallet-outline' },
  { id: 'stripe', title: t('Cartão com Stripe', 'Tarjeta con Stripe'), hint: t('Pagamento seguro no Stripe.', 'Paga de forma segura en Stripe.'), icon: 'card-outline' },
  { id: 'mobile', title: t('Pagamento móvel', 'Pago móvil'), hint: t('Paga com os dados desta loja.', 'Paga con los datos de esta tienda.'), icon: 'phone-portrait-outline' },
  { id: 'cash', title: t('Pagamento na entrega', 'Pago al recibir'), hint: t('Paga em dinheiro na entrega.', 'Paga en efectivo durante la entrega.'), icon: 'cash-outline' },
  { id: 'pos', title: t('Terminal de pagamento', 'Punto de venta'), hint: t('Paga com cartão na entrega.', 'Paga con tarjeta al entregar tu pedido.'), icon: 'card-outline' },
  { id: 'transfer', title: t('Transferência bancária', 'Transferencia bancaria'), hint: t('Transfere para a conta desta loja.', 'Transfiere a la cuenta de esta tienda.'), icon: 'business-outline' },
];

const customMethods = (configuration?: StoreConfiguration) => (configuration?.paymentDetails?.customMethods || []).filter(item => item.enabled && item.name?.trim() && item.instructions?.trim());
const customFor = (method: PaymentMethod, configuration?: StoreConfiguration) => method.startsWith('custom:') ? customMethods(configuration).find(item => `custom:${item.id}` === method) : undefined;

export function paymentLabel(method: PaymentMethod, configuration?: StoreConfiguration) {
  return customFor(method, configuration)?.name || BUILT_IN.find(option => option.id === method)?.title || t('Outro método', 'Otro método');
}

function recipientFor(method: PaymentMethod, configuration?: StoreConfiguration) {
  if (method === 'mobile') return configuration?.paymentDetails?.mobilePayment;
  if (method === 'transfer') return configuration?.paymentDetails?.bankTransfer;
  return null;
}

function configured(method: PaymentMethod, configuration?: StoreConfiguration) {
  if (method === 'paypal') return configuration?.paymentProviders?.paypal?.enabled === true && configuration.paymentProviders.paypal.methods?.paypal === true;
  if (method === 'stripe') return configuration?.paymentProviders?.stripe?.enabled === true;
  const flags = configuration?.payments;
  if (method === 'cash') return flags?.efectivo !== false && flags?.['al-recibir'] !== false;
  if (method === 'pos') return flags?.['punto-venta-entrega'] === true;
  if (method === 'mobile') return flags?.['pago-movil'] === true && Boolean(recipientFor(method, configuration));
  if (method === 'transfer') return flags?.transferencia === true && Boolean(recipientFor(method, configuration));
  return Boolean(customFor(method, configuration));
}

export function PaymentMethods({ configuration, method, onMethod }: Props) {
  const brand=useBrand();
  const options = [...BUILT_IN, ...customMethods(configuration).map((item): Option => ({ id: `custom:${item.id}`, title: item.name.trim(), hint: t('Efetua o pagamento e indica a referência.', 'Paga y luego indica la referencia.'), icon: 'wallet-outline' }))]
    .filter(option => configured(option.id, configuration));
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
