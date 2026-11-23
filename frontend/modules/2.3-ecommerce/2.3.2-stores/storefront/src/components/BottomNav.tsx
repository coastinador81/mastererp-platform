import Ionicons from '@expo/vector-icons/Ionicons';
import { Link, usePathname } from 'expo-router';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { colors, contentWidth, spacing } from '../theme';
import { useStore } from '../store/StoreProvider';
import { useBrand } from '../brand';

const items = [
  { label: 'Inicio', icon: 'home-outline', activeIcon: 'home', path: '/' },
  { label: 'Explorar', icon: 'search-outline', activeIcon: 'search', path: '/catalog' },
  { label: 'Ofertas', icon: 'pricetag-outline', activeIcon: 'pricetag', path: '/offers' },
  { label: 'Pedidos', icon: 'bag-handle-outline', activeIcon: 'bag-handle', path: '/orders' },
  { label: 'Cuenta', icon: 'person-outline', activeIcon: 'person', path: '/account' },
] as const;

export function BottomNav() {
  const pathname = usePathname();
  const { cart } = useStore();
  const brand = useBrand();
  const count = cart.reduce((total, line) => total + line.quantity, 0);
  return <View style={styles.shell}><View style={styles.nav}>{items.map(item => {
    const target = item.path.split('?')[0];
    const active = target === '/' ? pathname === '/' : pathname.startsWith(target);
    return <Link key={item.label} href={item.path} prefetch asChild><Pressable style={styles.item} accessibilityLabel={item.label}>
        <View><Ionicons name={active ? item.activeIcon : item.icon} size={22} color={active ? brand.primary : colors.muted} />
          {item.label === 'Pedidos' && count ? <View style={styles.badge}><Text style={styles.badgeText}>{count}</Text></View> : null}
        </View><Text style={[styles.label, active && styles.active, active && { color: brand.primaryDark }]}>{item.label}</Text>
      </Pressable></Link>;
  })}</View></View>;
}

const styles = StyleSheet.create({
  shell: { borderTopWidth: 1, borderTopColor: colors.line, backgroundColor: colors.surface },
  nav: { width: '100%', maxWidth: contentWidth, minHeight: 76, alignSelf: 'center', flexDirection: 'row', paddingHorizontal: spacing.sm },
  item: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 4 },
  label: { color: colors.muted, fontSize: 9, fontWeight: '700' }, active: { color: colors.primaryDark },
  badge: { position: 'absolute', top: -7, right: -10, minWidth: 18, height: 18, paddingHorizontal: 4, alignItems: 'center', justifyContent: 'center', borderRadius: 9, backgroundColor: colors.offer, borderWidth: 2, borderColor: colors.surface },
  badgeText: { color: colors.surface, fontSize: 9, fontWeight: '900' },
});
