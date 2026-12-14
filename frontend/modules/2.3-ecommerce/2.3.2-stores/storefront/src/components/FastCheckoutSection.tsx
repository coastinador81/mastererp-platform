import Ionicons from '@expo/vector-icons/Ionicons';
import type { PropsWithChildren } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { useBrand } from '../brand';
import { storeCopy as t } from '../storefront-copy';
import { colors } from '../theme';

type Props = PropsWithChildren<{ title: string; icon: keyof typeof Ionicons.glyphMap; summary: string; open: boolean; complete: boolean; onToggle: () => void }>;

export function FastCheckoutSection({ title, icon, summary, open, complete, onToggle, children }: Props) {
  const brand = useBrand();
  return <View style={styles.section}>
    <Pressable accessibilityRole="button" accessibilityLabel={`${title}: ${open ? t("storefront.47160d85e43b2bf18723") : t("storefront.6b8b7260ddc1e1f92ec7")}`}
      accessibilityState={{ expanded: open }} onPress={onToggle} style={styles.heading}>
      <Ionicons name={icon} size={20} color={brand.primaryDark} />
      <Text style={[styles.title, { color: brand.primaryDark }]}>{title}</Text>
      {complete && <Ionicons accessibilityLabel={t("storefront.9713916cb97a0b54db80")} name="checkmark-circle-outline" size={18} color={brand.primaryDark} />}
      <Ionicons name={open ? 'chevron-up' : 'chevron-down'} size={16} color={brand.primaryDark} />
    </Pressable>
    <Text style={styles.summary}>{summary}</Text>
    {open && <View style={styles.body}>{children}</View>}
  </View>;
}
const styles = StyleSheet.create({
  section: { padding: 14, borderWidth: 1, borderColor: colors.line, borderRadius: 18, backgroundColor: colors.surface, gap: 10 },
  heading: { minHeight: 44, flexDirection: 'row', alignItems: 'center', gap: 8 },
  title: { flex: 1, fontSize: 16, fontWeight: '800' },
  summary: { color: colors.muted, fontSize: 12, lineHeight: 18 },
  body: { gap: 12, paddingTop: 12, borderTopWidth: 1, borderTopColor: colors.line },
});
