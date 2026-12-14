import Ionicons from '@expo/vector-icons/Ionicons';
import { useRouter } from 'expo-router';
import type { PropsWithChildren } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { useBrand } from '../brand';
import { colors, spacing } from '../theme';
import { storeCopy as t } from '../storefront-copy';
import { Screen } from './Screen';

type Props = PropsWithChildren<{ title: string; subtitle: string }>;

/** Shared account surface; store branding and the persistent shell stay upstream. */
export function AccountPage({ title, subtitle, children }: Props) {
  const router = useRouter();
  const brand = useBrand();
  return <Screen background={colors.canvas}>
    <View style={styles.page}>
      <Pressable accessibilityRole="link" style={styles.back} onPress={() => {
        if (router.canGoBack()) router.back(); else router.replace('/account');
      }}>
        <Ionicons name="arrow-back" size={19} color={brand.primary} />
        <Text style={[styles.backText, { color: brand.primary }]}>{t("storefront.2bae4098db597223667b")}</Text>
      </Pressable>
      <View style={styles.heading}>
        <Text accessibilityRole="header" style={[styles.title, { color: brand.primary }]}>{title}</Text>
        <Text style={styles.subtitle}>{subtitle}</Text>
      </View>
      {children}
    </View>
  </Screen>;
}

const styles = StyleSheet.create({
  page: { width: '100%', paddingTop: 12, paddingBottom: 24, gap: spacing.md },
  back: { alignSelf: 'flex-start', minHeight: 44, flexDirection: 'row', alignItems: 'center', gap: 8 },
  backText: { fontSize: 13, fontWeight: '700' },
  heading: { gap: 8, marginBottom: 4 },
  title: { fontSize: 25, lineHeight: 31, fontWeight: '800' },
  subtitle: { fontSize: 13, lineHeight: 20, color: colors.muted },
});
