import { storeCopy as t } from '../storefront-copy';
import Ionicons from '@expo/vector-icons/Ionicons';
import type { ReactNode } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { useBrand } from '../brand';

type PaginationProps = {
  page: number;
  pageSize: number;
  totalItems: number;
  onPageChange: (page: number) => void;
};

const visiblePages = (page: number, totalPages: number) => {
  const start = Math.max(1, Math.min(page - 1, totalPages - 2));
  return Array.from({ length: Math.min(3, totalPages) }, (_, index) => start + index);
};

export function Pagination({ page, pageSize, totalItems, onPageChange }: PaginationProps) {
  const brand = useBrand();
  const totalPages = Math.max(1, Math.ceil(totalItems / pageSize));
  if (totalPages <= 1) return null;
  const from = (page - 1) * pageSize + 1;
  const to = Math.min(page * pageSize, totalItems);

  return <View style={styles.shell} accessibilityRole="toolbar" accessibilityLabel={t('storefront.pagination.label')}>
    <Text style={styles.summary}>{t('storefront.pagination.range', { from, to, total: totalItems })}</Text>
    <View style={styles.controls}>
      <PageButton label={t('storefront.pagination.previous')} disabled={page <= 1} onPress={() => onPageChange(page - 1)}><Ionicons name="chevron-back" size={17} color={page <= 1 ? '#a7afa9' : brand.primaryDark} /></PageButton>
      {visiblePages(page, totalPages).map(value => <Pressable key={value} style={[styles.page, value === page && { borderColor: brand.primary, backgroundColor: brand.primary }]} onPress={() => onPageChange(value)} accessibilityRole="button" accessibilityLabel={t('storefront.pagination.page', { number: value })} accessibilityState={{ selected: value === page }}><Text style={[styles.pageText, value === page && styles.pageTextActive]}>{value}</Text></Pressable>)}
      <PageButton label={t('storefront.pagination.next')} disabled={page >= totalPages} onPress={() => onPageChange(page + 1)}><Ionicons name="chevron-forward" size={17} color={page >= totalPages ? '#a7afa9' : brand.primaryDark} /></PageButton>
    </View>
    <Text style={styles.pages}>{t('storefront.pagination.total', { page, total: totalPages })}</Text>
  </View>;
}

function PageButton({ children, label, disabled, onPress }: { children: ReactNode; label: string; disabled: boolean; onPress: () => void }) {
  return <Pressable style={[styles.page, disabled && styles.disabled]} disabled={disabled} onPress={onPress} accessibilityRole="button" accessibilityLabel={label} accessibilityState={{ disabled }}>{children}</Pressable>;
}

const styles = StyleSheet.create({
  shell: { marginTop: 24, paddingTop: 18, paddingBottom: 8, borderTopWidth: 1, borderTopColor: '#e7ece7', alignItems: 'center', gap: 10 },
  summary: { color: '#69726e', fontSize: 11 },
  controls: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 7 },
  page: { minWidth: 38, height: 38, paddingHorizontal: 8, borderWidth: 1, borderColor: '#dfe5e0', borderRadius: 11, backgroundColor: '#fff', alignItems: 'center', justifyContent: 'center' },
  disabled: { opacity: .5, backgroundColor: '#F7F8FA' },
  pageText: { color: '#6B7280', fontSize: 12, fontWeight: '800' },
  pageTextActive: { color: '#fff' },
  pages: { color: '#87908a', fontSize: 10 },
});
