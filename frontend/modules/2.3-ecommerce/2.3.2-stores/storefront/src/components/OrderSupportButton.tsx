import Ionicons from '@expo/vector-icons/Ionicons';
import { Linking, Pressable, StyleSheet, Text } from 'react-native';
import { useBrand } from '../brand';
import { orderSupportUrl } from '../order-support.mjs';
import { storeCopy as t } from '../storefront-copy';
import { colors } from '../theme';
import { useCartFeedback } from './CartFeedback';

export function OrderSupportButton({ phone, number }: { phone?: string | null; number: string }) {
  const brand = useBrand(), feedback = useCartFeedback();
  const url = orderSupportUrl(phone, number, t('Olá, preciso de ajuda com a encomenda', 'Hola, necesito ayuda con mi pedido'));
  if (!url) return null;
  return <Pressable accessibilityRole="link" accessibilityLabel={t('Preciso de ajuda com a encomenda. Abrir WhatsApp.', 'Necesito ayuda con mi pedido. Abrir WhatsApp.')}
    style={styles.button} onPress={() => void Linking.openURL(url).catch(() => feedback.showToast(t('Não foi possível abrir o WhatsApp.', 'No se pudo abrir WhatsApp.'), 'error'))}>
    <Ionicons name="logo-whatsapp" size={20} color={brand.primary} /><Text style={[styles.label, { color: brand.primary }]}>{t('Preciso de ajuda com a encomenda', 'Necesito ayuda con mi pedido')}</Text>
  </Pressable>;
}
const styles = StyleSheet.create({
  button: { minHeight: 48, paddingHorizontal: 14, paddingVertical: 10, borderWidth: 1, borderColor: colors.line, borderRadius: 14, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, backgroundColor: colors.surface },
  label: { flexShrink: 1, fontSize: 13, lineHeight: 19, fontWeight: '800' },
});
