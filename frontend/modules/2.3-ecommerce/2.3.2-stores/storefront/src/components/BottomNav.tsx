import Ionicons from '@expo/vector-icons/Ionicons';
import { Fragment } from 'react';
import { Link, usePathname } from 'expo-router';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { colors, contentWidth, spacing } from '../theme';
import { useStore } from '../store/StoreProvider';
import { useBrand } from '../brand';

const items = [
  { label: 'Inicio', icon: 'home-outline', activeIcon: 'home', path: '/' },
  { label: 'Buscar', icon: 'search-outline', activeIcon: 'search', path: '/catalog' },
  { label: 'Carrito', icon: 'bag-handle-outline', activeIcon: 'bag-handle', path: '/cart' },
  { label: 'Favoritos', icon: 'heart-outline', activeIcon: 'heart', path: null },
  { label: 'Cuenta', icon: 'person-outline', activeIcon: 'person', path: '/account' },
] as const;

export function BottomNav() {
  const pathname = usePathname();
  const { cart } = useStore();
  const brand = useBrand();
  const count = cart.reduce((total, line) => total + line.quantity, 0);
  return <View style={styles.shell}><View style={styles.nav}>{items.map(item => {
    const active = item.path ? (item.path === '/' ? pathname === '/' : pathname.startsWith(item.path)) : false;
    const control = <Pressable style={[styles.item, active && { borderTopColor: brand.primary }]} accessibilityLabel={item.label} accessibilityState={{ selected: active, disabled: !item.path }} disabled={!item.path}>
        <View><Ionicons name={active ? item.activeIcon : item.icon} size={22} color={active ? brand.primary : colors.muted} />
          {item.label === 'Carrito' && count ? <View style={styles.badge}><Text style={styles.badgeText}>{count}</Text></View> : null}
        </View><Text style={[styles.label, active && styles.active, active && { color: brand.primaryDark }, !item.path && styles.disabledLabel]}>{item.label}</Text>
      </Pressable>;
    return item.path ? <Link key={item.label} href={item.path} prefetch asChild>{control}</Link> : <Fragment key={item.label}>{control}</Fragment>;
  })}</View></View>;
}

const styles = StyleSheet.create({
  shell: { borderTopWidth: 1, borderTopColor: colors.line, backgroundColor: colors.surface },
  nav: { width: '100%', maxWidth: contentWidth, minHeight: 76, alignSelf: 'center', flexDirection: 'row', paddingHorizontal: spacing.sm },
  item: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 4, borderTopWidth: 3, borderTopColor: 'transparent' },
  label: { color: colors.muted, fontSize: 9, fontWeight: '700' }, active: { color: colors.primaryDark }, disabledLabel: { color: '#a3aaa5' },
  badge: { position: 'absolute', top: -7, right: -10, minWidth: 18, height: 18, paddingHorizontal: 4, alignItems: 'center', justifyContent: 'center', borderRadius: 9, backgroundColor: colors.offer, borderWidth: 2, borderColor: colors.surface },
  badgeText: { color: colors.surface, fontSize: 9, fontWeight: '900' },
});
