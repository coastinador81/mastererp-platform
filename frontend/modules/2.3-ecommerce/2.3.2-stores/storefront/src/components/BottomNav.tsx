import Ionicons from '@expo/vector-icons/Ionicons';
import { Link, usePathname } from 'expo-router';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { colors, contentWidth, spacing } from '../theme';
import { useStore } from '../store/StoreProvider';
import { useBrand } from '../brand';

type BottomNavProps = { assistantOpen: boolean; onAssistantToggle: () => void };

export function BottomNav({ assistantOpen, onAssistantToggle }: BottomNavProps) {
  const pathname = usePathname();
  const { cart } = useStore();
  const brand = useBrand();
  const count = cart.reduce((total, line) => total + line.quantity, 0);
  return <View style={styles.shell}><View style={styles.nav}>
    <NavItem label="Inicio" path="/" icon="home-outline" activeIcon="home" active={pathname === '/'} />
    <NavItem label="Comprar" path="/catalog" icon="search-outline" activeIcon="search" active={pathname.startsWith('/catalog')} />
    <Pressable style={styles.aiItem} onPress={onAssistantToggle} accessibilityRole="button" accessibilityLabel={assistantOpen ? 'Cerrar asistente IA' : 'Abrir asistente IA'} accessibilityState={{ selected: assistantOpen, expanded: assistantOpen }}>
      <View style={[styles.aiButton, { backgroundColor: brand.primary, shadowColor: brand.primaryDark }, assistantOpen && styles.aiButtonOpen]}><Ionicons name="sparkles" size={23} color={brand.primaryDark} /></View>
      <Text style={[styles.aiLabel, { color: brand.primaryDark }]}>IA</Text>
    </Pressable>
    <NavItem label="Carrito" path="/cart" icon="cart-outline" activeIcon="cart" active={pathname.startsWith('/cart')} count={count} />
    <NavItem label="Perfil" path="/profile" icon="person-outline" activeIcon="person" active={pathname.startsWith('/profile')} />
  </View></View>;
}

function NavItem({ label, path, icon, activeIcon, active, count = 0 }: { label: string; path: '/' | '/catalog' | '/cart' | '/profile'; icon: React.ComponentProps<typeof Ionicons>['name']; activeIcon: React.ComponentProps<typeof Ionicons>['name']; active: boolean; count?: number }) {
  const brand = useBrand();
  const control = <Pressable style={styles.item} accessibilityLabel={label} accessibilityRole="link" accessibilityState={{ selected: active }}>
    <View><Ionicons name={active ? activeIcon : icon} size={22} color={active ? brand.primaryDark : colors.muted} />
      {label === 'Carrito' && count ? <View style={[styles.badge, { backgroundColor: brand.primary }]}><Text style={[styles.badgeText, { color: brand.primaryInk }]}>{count}</Text></View> : null}
    </View><Text style={[styles.label, active && styles.active, active && { color: brand.primaryDark }]}>{label}</Text>
  </Pressable>;
  return <Link href={path} prefetch asChild>{control}</Link>;
}

const styles = StyleSheet.create({
  shell: { position: 'relative', zIndex: 30, elevation: 30, borderTopWidth: 1, borderTopColor: colors.line, backgroundColor: colors.surface, overflow: 'visible' },
  nav: { width: '100%', maxWidth: contentWidth, minHeight: 76, alignSelf: 'center', flexDirection: 'row', paddingHorizontal: spacing.sm, overflow: 'visible' },
  item: { flex: 1, minWidth: 0, alignItems: 'center', justifyContent: 'center', gap: 4 },
  aiItem: { position: 'relative', flex: 1, minWidth: 0, alignItems: 'center', justifyContent: 'flex-end', paddingBottom: 9 },
  aiButton: { position: 'absolute', top: -27, width: 58, height: 58, alignItems: 'center', justifyContent: 'center', borderWidth: 4, borderColor: colors.surface, borderRadius: 29, shadowOpacity: .18, shadowRadius: 10, shadowOffset: { width: 0, height: 3 }, elevation: 8 },
  aiButtonOpen: { borderColor: '#eaf2d7', transform: [{ scale: 1.04 }] },
  aiLabel: { fontSize: 9, fontWeight: '900' },
  label: { color: colors.muted, fontSize: 9, fontWeight: '700' }, active: { color: colors.primaryDark },
  badge: { position: 'absolute', top: -7, right: -10, minWidth: 18, height: 18, paddingHorizontal: 4, alignItems: 'center', justifyContent: 'center', borderRadius: 9, borderWidth: 2, borderColor: colors.surface },
  badgeText: { fontSize: 9, fontWeight: '900' },
});
