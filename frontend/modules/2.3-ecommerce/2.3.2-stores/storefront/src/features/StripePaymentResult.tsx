import Ionicons from '@expo/vector-icons/Ionicons';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { clearCheckoutKey, loadStripeCheckoutStatus } from '../api';
import { useBrand } from '../brand';
import { OrderSuccess } from '../components/OrderSuccess';
import { storeCopy as t } from '../storefront-copy';
import { startLogin } from '../auth';
import { Screen } from '../components/Screen';
import { useStore } from '../store/StoreProvider';
import { colors, radii, spacing } from '../theme';

type Status = { order_number: string; order_status: string; payment_status: string };

export function StripePaymentResult() {
  const brand = useBrand(), router = useRouter();
  const { authenticated, clearCart, sessionLoading } = useStore();
  const cartCleared = useRef(false);
  const params = useLocalSearchParams<{ order_id?: string; cancelled?: string }>();
  const [status, setStatus] = useState<Status | null>(null), [failed, setFailed] = useState(false);
  const [exhausted, setExhausted] = useState(false);
  const cancelled = params.cancelled === '1';
  const sessionUnavailable = !sessionLoading && !authenticated;
  useEffect(() => {
    if (!params.order_id || cancelled || sessionLoading || !authenticated) return;
    let active = true, attempts = 0, timer: ReturnType<typeof setTimeout> | undefined;
    const refresh = async () => {
      try {
        const value = await loadStripeCheckoutStatus(params.order_id!);
        if (!active) return;
        setStatus(value);
        if (value.payment_status !== 'PAID') {
          if (++attempts < 8) timer = setTimeout(refresh, 1500);
          else setExhausted(true);
        }
      } catch { if (active) setFailed(true); }
    };
    void refresh();
    return () => { active = false; if (timer) clearTimeout(timer); };
  }, [authenticated, cancelled, params.order_id, sessionLoading]);
  const paid = status?.payment_status === 'PAID';
  useEffect(() => {
    if (paid && !cartCleared.current) {
      cartCleared.current = true; clearCheckoutKey(); clearCart();
    }
  }, [clearCart, paid]);
  if (paid && status && params.order_id) return <Screen background={colors.canvas}><OrderSuccess id={params.order_id} number={status.order_number} paid payment="Stripe" /></Screen>;
  const unavailable = failed || sessionUnavailable;
  const title = cancelled ? 'Pago cancelado' : paid ? '¡Pago confirmado!' : unavailable ? 'No pudimos consultar el pago' : exhausted ? t('Pagamento pendente de confirmação', 'Pago pendiente de confirmación') : 'Confirmando tu pago…';
  const copy = cancelled ? 'El pago no está confirmado. Consulta el pedido antes de volver a pagar.' : paid
    ? `El pedido ${status?.order_number || ''} quedó pagado y confirmado.`
    : unavailable ? 'Consulta Mis compras antes de intentar nuevamente.' : exhausted ? t('Ainda não recebemos a confirmação do pagamento. Consulte a encomenda antes de voltar a pagar.', 'Aún no recibimos la confirmación del pago. Consulta el pedido antes de volver a pagar.') : 'Stripe procesó el regreso. Esperamos la confirmación firmada para actualizar el pedido.';
  return <Screen><View style={styles.card}>
    <Ionicons name={cancelled ? 'close-circle-outline' : paid ? 'checkmark-circle' : 'time-outline'} size={70}
      color={paid ? colors.success : cancelled || failed ? colors.danger : brand.primary}/>
    <Text style={styles.title}>{title}</Text><Text style={styles.copy}>{copy}</Text>
    <Pressable style={[styles.primary, { backgroundColor: brand.primary }]} onPress={() => router.replace('/orders')}>
      <Text style={styles.primaryText}>Ver mis compras</Text>
    </Pressable>
    {sessionUnavailable ? <Pressable onPress={() => void startLogin()}><Text style={[styles.link, { color: brand.primaryDark }]}>Iniciar sesión para consultar el pago</Text></Pressable> : null}
    {cancelled ? <Pressable onPress={() => router.replace('/checkout')}><Text style={[styles.link, { color: brand.primaryDark }]}>Volver al checkout</Text></Pressable> : null}
  </View></Screen>;
}

const styles = StyleSheet.create({
  card: { width: '100%', maxWidth: 560, alignSelf: 'center', alignItems: 'center', marginTop: 60, padding: 42,
    gap: spacing.md, borderWidth: 1, borderColor: colors.line, borderRadius: radii.lg, backgroundColor: colors.surface },
  title: { color: colors.ink, fontSize: 26, fontWeight: '900', textAlign: 'center' },
  copy: { color: colors.muted, lineHeight: 21, textAlign: 'center' },
  primary: { minHeight: 50, justifyContent: 'center', marginTop: spacing.sm, paddingHorizontal: spacing.lg, borderRadius: radii.md },
  primaryText: { color: colors.surface, fontWeight: '900' }, link: { fontWeight: '800' },
});
