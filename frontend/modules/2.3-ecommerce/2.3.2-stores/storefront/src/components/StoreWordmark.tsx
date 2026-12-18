import { Image, Platform, StyleSheet, Text, View } from 'react-native';
import { useBrand } from '../brand';

export const isTumandaitoStore = (name: string) => name.toLocaleLowerCase('es').replace(/[^a-z]/g, '').includes('tumandaito');

export function BrandLogo({ style, accessibilityLabel = 'Tu Mandaito', onError, main = false }: { style: object; accessibilityLabel?: string; onError?: () => void; main?: boolean }) {
  return Platform.OS === 'web'
    ? <img src={main ? "/tumandaito-logo-blue-v2.jpeg" : "/tumandaito-logo.png"} alt={accessibilityLabel} onError={onError} style={{ ...StyleSheet.flatten(style), objectFit: 'contain' } as React.CSSProperties} />
    : <Image source={main ? require('../../public/tumandaito-logo-blue-v2.jpeg') : require('../../public/tumandaito-logo.png')} style={style} resizeMode="contain" accessibilityLabel={accessibilityLabel} onError={onError} />;
}

export function StoreWordmark({ name, footer = false }: { name: string; footer?: boolean }) {
  const brand = useBrand();
  if (!isTumandaitoStore(name)) return <Text style={[styles.generic, footer && styles.genericFooter, { color: brand.primaryDark }]} numberOfLines={1}>{name}</Text>;
  return <BrandLogo main={!footer} style={[styles.logo, footer && styles.logoFooter]} />;
}

export function StoreWordmarkBlock({ name }: { name: string }) {
  return <View style={styles.block}><StoreWordmark name={name} />{isTumandaitoStore(name) ? <Text style={styles.tagline}>Sin dar tantas vueltas.</Text> : null}</View>;
}

const styles = StyleSheet.create({
  block: { alignItems: 'center' },
  logo: { width: 189, height: 63 },
  logoFooter: { width: 142, height: 48 },
  tagline: { marginTop: 1, color: '#003B71', fontSize: 8, fontWeight: '600', letterSpacing: .4 },
  generic: { maxWidth: 240, color: '#202124', fontSize: 22, lineHeight: 27, fontWeight: '900', textAlign: 'center' },
  genericFooter: { fontSize: 16, lineHeight: 20 },
});
