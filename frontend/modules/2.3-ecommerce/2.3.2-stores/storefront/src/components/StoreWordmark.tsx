import { StyleSheet, Text, View } from 'react-native';
import { useBrand } from '../brand';

export const isTumandaitoStore = (name: string) => name.toLocaleLowerCase('es').replace(/[^a-z]/g, '').includes('tumandaito');

export function StoreWordmark({ name, footer = false }: { name: string; footer?: boolean }) {
  const brand = useBrand();
  if (!isTumandaitoStore(name)) return <Text style={[styles.generic, footer && styles.genericFooter, { color: brand.primaryDark }]} numberOfLines={1}>{name}</Text>;
  return <Text style={[styles.wordmark, footer && styles.wordmarkFooter]} accessibilityLabel="Tumandaito">tuman<Text style={styles.accent}>da</Text>ito</Text>;
}

export function StoreWordmarkBlock({ name }: { name: string }) {
  return <View style={styles.block}><StoreWordmark name={name} />{isTumandaitoStore(name) ? <Text style={styles.tagline}>Sin dar tantas vueltas.</Text> : null}</View>;
}

const styles = StyleSheet.create({
  block: { alignItems: 'center' },
  wordmark: { color: '#176b4a', fontSize: 28, lineHeight: 30, fontWeight: '900', letterSpacing: -1.8, textAlign: 'center' },
  wordmarkFooter: { fontSize: 20, lineHeight: 23, letterSpacing: -1.2 },
  accent: { color: '#f38f32' },
  tagline: { marginTop: 1, color: '#6b8877', fontSize: 8, fontWeight: '900', letterSpacing: .7, textTransform: 'uppercase' },
  generic: { maxWidth: 240, color: '#18201e', fontSize: 22, lineHeight: 27, fontWeight: '900', textAlign: 'center' },
  genericFooter: { fontSize: 16, lineHeight: 20 },
});
