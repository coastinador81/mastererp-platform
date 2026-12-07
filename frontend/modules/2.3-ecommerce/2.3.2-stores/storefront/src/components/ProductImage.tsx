import Ionicons from '@expo/vector-icons/Ionicons';
import { useState } from 'react';
import { Image, Platform, StyleSheet, View } from 'react-native';
import { useBrand } from '../brand';

export function ProductImage({ uri, style, resizeMode = 'cover', iconSize = 36 }: { uri?: string | null; style: object; resizeMode?: 'cover' | 'contain' | 'stretch' | 'center'; iconSize?: number }) {
  const brand = useBrand();
  const [failedImageUri, setFailedImageUri] = useState<string | null>(null);
  const [failedLogoFor, setFailedLogoFor] = useState<string | null>(null);
  const imageFailed = Boolean(uri && failedImageUri === uri);
  const logoIdentity = uri || '__missing_product_image__';
  const logoFailed = failedLogoFor === logoIdentity;

  if (uri && !imageFailed) {
    return <Image source={{ uri }} style={style} resizeMode={resizeMode} onError={() => setFailedImageUri(uri)} accessibilityIgnoresInvertColors />;
  }

  return <View style={[style, styles.fallback, { backgroundColor: brand.primarySoft }]}>
    {Platform.OS === 'web' && !logoFailed
      ? <Image source={{ uri: '/tumandaito-logo.svg' }} style={styles.logo} resizeMode="contain" onError={() => setFailedLogoFor(logoIdentity)} accessibilityLabel="Tu Mandaito" />
      : <Ionicons name="cart-outline" size={iconSize} color={brand.primaryDark} accessibilityLabel="Imagen de producto no disponible" />}
  </View>;
}

const styles = StyleSheet.create({
  fallback: { alignItems: 'center', justifyContent: 'center', padding: 10 },
  logo: { width: '80%', height: '72%' },
});
