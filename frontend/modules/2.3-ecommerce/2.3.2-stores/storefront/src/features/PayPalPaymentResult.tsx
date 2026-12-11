import {useLocalSearchParams, useRouter} from 'expo-router';
import {useEffect, useRef, useState} from 'react';
import {Pressable, Text, View} from 'react-native';
import {clearCheckoutKey, loadPayPalStatus} from '../api';
import {OrderSuccess} from '../components/OrderSuccess';
import {colors} from '../theme';
import {Screen} from '../components/Screen';
import {useStore} from '../store/StoreProvider';
import {useBrand} from '../brand';
import {startLogin} from '../auth';

type Status = Awaited<ReturnType<typeof loadPayPalStatus>>;
export function PayPalPaymentResult() {
  const {order_id: orderId, cancelled} = useLocalSearchParams<{order_id?: string; cancelled?: string}>();
  const {authenticated, sessionLoading, clearCart} = useStore();
  const clearPaidCart = useRef(clearCart);
  useEffect(() => {clearPaidCart.current = clearCart;}, [clearCart]);
  const [status, setStatus] = useState<Status | null>(null), [error, setError] = useState(false);
  const [retry, setRetry] = useState(0), [busy, setBusy] = useState(false);
  const router = useRouter(), brand = useBrand();
  useEffect(() => {
    if (!authenticated || sessionLoading || !/^[a-f0-9-]{36}$/i.test(orderId || '')) return;
    let active = true, timer: ReturnType<typeof setTimeout> | undefined, attempts = 0;
    const refresh = async (capture = false) => {
      try {
        setBusy(true); setError(false);
        let result = await loadPayPalStatus(orderId!);
        if (!active) return;
        if (capture && !['PAID', 'FAILED'].includes(result.payment_status)) result = await loadPayPalStatus(orderId!, true);
        if (!active) return;
        setStatus(result);
        if (result.payment_status === 'PAID') {clearCheckoutKey(); clearPaidCart.current();}
        else if (!['FAILED', 'EXPIRED'].includes(result.payment_status) && ++attempts < 8) timer = setTimeout(() => void refresh(), 2000);
      } catch {if (active) setError(true);} finally {if (active) setBusy(false);}
    };
    void refresh(cancelled !== '1');
    return () => {active = false; if (timer) clearTimeout(timer);};
  }, [authenticated, sessionLoading, orderId, cancelled, retry]);
  const paid = status?.payment_status === 'PAID';
  if (paid && status && orderId) return <Screen background={colors.canvas}><OrderSuccess id={orderId} number={status.order_number} paid payment="PayPal" /></Screen>;
  const title = paid ? 'Pago confirmado' : error ? 'No pudimos verificar el pago' : status?.payment_status === 'FAILED' ? 'Pago rechazado' : 'Pago pendiente de confirmación';
  return <Screen><View style={{maxWidth: 560, alignSelf: 'center', padding: 32, gap: 20}}>
    <Text accessibilityRole="header" style={{fontSize: 26, fontWeight: '800'}}>{title}</Text>
    <Text>{paid ? `El pago del pedido ${status.order_number} está registrado.` : 'Consulta el estado del pedido antes de pagar otra vez. Volver o cerrar PayPal no confirma ni cancela un cobro.'}</Text>
    {!authenticated && !sessionLoading ? <Pressable onPress={() => void startLogin()}><Text>Iniciar sesión para consultar el pago</Text></Pressable> : null}
    {!paid && authenticated ? <Pressable disabled={busy} onPress={() => setRetry(value => value + 1)}><Text style={{color: brand.primary}}>Volver a verificar</Text></Pressable> : null}
    <Pressable onPress={() => router.replace('/orders')}><Text style={{color: brand.primary}}>Ver mis compras</Text></Pressable>
    {!paid && cancelled === '1' ? <Pressable onPress={() => router.replace('/checkout')}><Text>Volver al checkout</Text></Pressable> : null}
  </View></Screen>;
}
