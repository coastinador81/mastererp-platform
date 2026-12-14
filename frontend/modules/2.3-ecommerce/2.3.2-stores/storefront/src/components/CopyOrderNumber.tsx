import Ionicons from '@expo/vector-icons/Ionicons';
import { useEffect, useRef, useState } from 'react';
import { Pressable, StyleSheet } from 'react-native';
import { copyText } from '../clipboard';
import { useBrand } from '../brand';
import { storeCopy as t } from '../storefront-copy';
import { useCartFeedback } from './CartFeedback';

export function CopyOrderNumber({ value, color }: { value: string; color?: string }) {
  const brand = useBrand(), feedback = useCartFeedback();
  const [copied, setCopied] = useState(false);
  const busy = useRef(false), timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => () => { if (timer.current) clearTimeout(timer.current); }, []);
  const copy = async () => {
    if (busy.current) return;
    busy.current = true;
    try {
      await copyText(value); setCopied(true);
      feedback.showToast(t('Número da encomenda copiado', 'Número de pedido copiado'));
      if (timer.current) clearTimeout(timer.current);
      timer.current = setTimeout(() => setCopied(false), 1500);
    } catch { feedback.showToast(t('Não foi possível copiar o número.', 'No se pudo copiar el número.'), 'error'); }
    finally { busy.current = false; }
  };
  return <Pressable style={styles.button} accessibilityRole="button" accessibilityLabel={copied ? t('Copiado', 'Copiado') : t('Copiar número da encomenda', 'Copiar número de pedido')} onPress={() => void copy()}>
    <Ionicons name={copied ? 'checkmark' : 'copy-outline'} size={18} color={color || brand.primary} />
  </Pressable>;
}
const styles = StyleSheet.create({ button: { width: 44, height: 44, alignItems: 'center', justifyContent: 'center' } });
