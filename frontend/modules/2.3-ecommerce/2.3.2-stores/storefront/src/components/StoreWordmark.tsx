import { Image, StyleSheet, Text, View } from 'react-native';
import { useBrand } from '../brand';

export const isTumandaitoStore = (name: string) => name.toLocaleLowerCase('es').replace(/[^a-z]/g, '').includes('tumandaito');

export function StoreWordmark({ name, logoUrl, footer = false }: { name: string; logoUrl?: string; footer?: boolean }) {
  const brand = useBrand();
  const officialLogo = logoUrl?.startsWith('https://') ? logoUrl : undefined;
  if (officialLogo) return <Image source={{ uri: officialLogo }} style={[styles.logo, footer && styles.logoFooter]} resizeMode="contain" accessibilityLabel={`${name} logo`} />;
  return <Text style={[styles.generic, footer && styles.genericFooter, { color: brand.primaryDark }]} numberOfLines={1}>{name}</Text>;
}

export function StoreWordmarkBlock({ name, logoUrl }: { name: string; logoUrl?: string }) {
  return <View style={styles.block}><StoreWordmark name={name} logoUrl={logoUrl} />{isTumandaitoStore(name) ? <Text style={styles.tagline}>Sin dar tantas vueltas.</Text> : null}</View>;
}

const styles = StyleSheet.create({
  block: { alignItems: 'center' },
  logo: { width: 178, height: 38 },
  logoFooter: { width: 142, height: 30 },
  tagline: { marginTop: 1, color: '#1c7032', fontSize: 8, fontWeight: '600', letterSpacing: .4 },
  generic: { maxWidth: 240, color: '#18201e', fontSize: 22, lineHeight: 27, fontWeight: '900', textAlign: 'center' },
  genericFooter: { fontSize: 16, lineHeight: 20 },
});
