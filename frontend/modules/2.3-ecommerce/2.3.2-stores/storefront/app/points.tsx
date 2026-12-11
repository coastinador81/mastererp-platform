import Ionicons from '@expo/vector-icons/Ionicons';
import { Link } from 'expo-router';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { AppLoading } from '@/components/AppLoading';
import { Screen } from '@/components/Screen';
import { useBrand } from '@/brand';
import { useStore } from '@/store/StoreProvider';
import { colors, radii, spacing } from '@/theme';
import { storeCopy as t } from '@/storefront-copy';

export default function PointsPage() {
  const { catalog, loading, error, refreshCatalog } = useStore();
  const brand = useBrand();

  if (loading && !catalog) {
    return <Screen><AppLoading title={t('A carregar a loja…', 'Cargando tienda…')} /></Screen>;
  }

  return <Screen>
    <View style={styles.page}>
      <View style={[styles.icon, { backgroundColor: brand.primarySoft }]}>
        <Ionicons name="star-outline" size={26} color={brand.primaryDark} />
      </View>
      <Text accessibilityRole="header" style={styles.title}>{t('Os seus pontos', 'Tus puntos')}</Text>
      {catalog && <Text style={[styles.status, { color: brand.primaryDark, backgroundColor: brand.primarySoft }]}>{t('Programa ainda não disponível', 'Programa todavía no disponible')}</Text>}
      <Text style={styles.message}>
        {catalog
          ? t(`O programa de pontos de ${catalog.store.name} ainda não está ativo. Pode continuar a comprar normalmente.`, `El programa de puntos de ${catalog.store.name} todavía no está activo. Puedes seguir comprando normalmente.`)
          : error || t('Não foi possível carregar a informação da loja.', 'No pudimos cargar la información de esta tienda.')}
      </Text>
      {catalog ? <Link href="/catalog" asChild>
        <Pressable style={StyleSheet.flatten([styles.button, { backgroundColor: brand.primary }])}>
          <Text style={[styles.buttonText, { color: brand.onPrimary }]}>{t('Continuar a comprar', 'Seguir comprando')}</Text>
        </Pressable>
      </Link> : <Pressable accessibilityRole="button" onPress={() => void refreshCatalog()}
        style={[styles.button, { backgroundColor: brand.primary }]}>
        <Text style={[styles.buttonText, { color: brand.onPrimary }]}>{t('Tentar novamente', 'Reintentar')}</Text>
      </Pressable>}
    </View>
  </Screen>;
}

const styles = StyleSheet.create({
  status: { paddingHorizontal: 14, paddingVertical: 8, borderRadius: radii.pill, fontSize: 13, fontWeight: '600', textAlign: 'center' },
  page: { alignItems: 'center', gap: spacing.md, paddingVertical: spacing.xl, paddingHorizontal: spacing.md },
  icon: { alignItems: 'center', justifyContent: 'center', height: 52, width: 52, borderRadius: radii.lg },
  title: { color: colors.ink, fontSize: 26, fontWeight: '900' },
  message: { color: colors.muted, textAlign: 'center', maxWidth: 340, lineHeight: 21 },
  button: { justifyContent: 'center', minHeight: 44, paddingHorizontal: spacing.lg, borderRadius: radii.md },
  buttonText: { fontWeight: '800' },
});
