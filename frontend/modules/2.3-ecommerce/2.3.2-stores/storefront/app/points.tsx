import Ionicons from '@expo/vector-icons/Ionicons';
import { Link } from 'expo-router';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { AppLoading } from '@/components/AppLoading';
import { Screen } from '@/components/Screen';
import { useBrand } from '@/brand';
import { useStore } from '@/store/StoreProvider';
import { colors, radii, spacing } from '@/theme';

export default function PointsPage() {
  const { catalog, loading, error, refreshCatalog } = useStore();
  const brand = useBrand();

  if (loading && !catalog) {
    return <Screen><AppLoading title="Cargando tienda…" /></Screen>;
  }

  return <Screen>
    <View style={styles.page}>
      <View style={[styles.icon, { backgroundColor: brand.primarySoft }]}>
        <Ionicons name="star-outline" size={26} color={brand.primaryDark} />
      </View>
      <Text accessibilityRole="header" style={styles.title}>Puntos</Text>
      <Text style={styles.message}>
        {catalog
          ? `El programa de puntos de ${catalog.store.name} todavía no está disponible.`
          : error || 'No pudimos cargar la información de esta tienda.'}
      </Text>
      {catalog ? <Link href="/catalog" asChild>
        <Pressable style={StyleSheet.flatten([styles.button, { backgroundColor: brand.primary }])}>
          <Text style={[styles.buttonText, { color: brand.onPrimary }]}>Ver productos</Text>
        </Pressable>
      </Link> : <Pressable accessibilityRole="button" onPress={() => void refreshCatalog()}
        style={[styles.button, { backgroundColor: brand.primary }]}>
        <Text style={[styles.buttonText, { color: brand.onPrimary }]}>Reintentar</Text>
      </Pressable>}
    </View>
  </Screen>;
}

const styles = StyleSheet.create({
  page: { alignItems: 'center', gap: spacing.md, paddingVertical: spacing.xl, paddingHorizontal: spacing.md },
  icon: { alignItems: 'center', justifyContent: 'center', height: 52, width: 52, borderRadius: radii.lg },
  title: { color: colors.ink, fontSize: 26, fontWeight: '900' },
  message: { color: colors.muted, textAlign: 'center', maxWidth: 340, lineHeight: 21 },
  button: { justifyContent: 'center', minHeight: 44, paddingHorizontal: spacing.lg, borderRadius: radii.md },
  buttonText: { fontWeight: '800' },
});
