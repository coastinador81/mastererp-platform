import { Image, Platform, StyleSheet, Text, View } from 'react-native';
import { useBrand } from '../brand';

export const isTumandaitoStore = (name: string) => name.toLocaleLowerCase('es').replace(/[^a-z]/g, '').includes('tumandaito');

export function BrandLogo({ style, accessibilityLabel = 'Tu Mandaito', onError }: { style: object; accessibilityLabel?: string; onError?: () => void }) {
  return Platform.OS === 'web'
    ? <img src="/tumandaito-logo.svg" alt={accessibilityLabel} onError={onError} style={{ ...StyleSheet.flatten(style), objectFit: 'contain' } as React.CSSProperties} />
    : <Image source={{ uri: '/tumandaito-logo.svg' }} style={style} resizeMode="contain" accessibilityLabel={accessibilityLabel} onError={onError} />;
}

export function StoreWordmark({ name, footer = false }: { name: string; footer?: boolean }) {
  const brand = useBrand();
  if (!isTumandaitoStore(name)) return <Text style={[styles.generic, footer && styles.genericFooter, { color: brand.primaryDark }]} numberOfLines={1}>{name}</Text>;
  return <BrandLogo style={[styles.logo, footer && styles.logoFooter]} />;
}

export function StoreWordmarkBlock({ name }: { name: string }) {
  const brand = useBrand();
  return <View style={styles.block}><StoreWordmark name={name} />{isTumandaitoStore(name) ? <Text style={[styles.tagline, { color: brand.primaryDark }]}>Sin dar tantas vueltas.</Text> : null}</View>;
}

const styles = StyleSheet.create({
  block: { alignItems: 'center' },
  logo: { width: 178, height: 38 },
  logoFooter: { width: 142, height: 30 },
  tagline: { marginTop: 1, color: '#0052bc', fontSize: 8, fontWeight: '600', letterSpacing: .4 },
  generic: { maxWidth: 240, color: '#18201e', fontSize: 22, lineHeight: 27, fontWeight: '900', textAlign: 'center' },
  genericFooter: { fontSize: 16, lineHeight: 20 },
});
