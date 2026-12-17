import Feather from '@expo/vector-icons/Feather';
import { Link, usePathname } from 'expo-router';
import { StyleSheet, Text, View } from 'react-native';
import { useBrand } from '../brand';
import { storeCopy as t } from '../storefront-copy';

const routes = [
  ['/account', 'user', 'account'], ['/profile', 'edit-2', 'profile'],
  ['/orders', 'package', 'orders'], ['/addresses', 'map-pin', 'addresses'],
  ['/payment-methods', 'credit-card', 'paymentMethods'], ['/notifications', 'bell', 'notifications'],
  ['/security', 'shield', 'security'], ['/privacy', 'lock', 'privacy'], ['/help', 'help-circle', 'help'],
] as const;
export function SalasDesktopAccountNav() {
  const pathname = usePathname();
  const brand = useBrand();
  return <View nativeID="salas-desktop-account-nav" style={styles.nav}>
    <Text style={[styles.title, { color: brand.primary }]}>{t('storefront.desktop.account')}</Text>
    {routes.map(([path, icon, key]) => {
      const active = pathname === path || (path === '/orders' && pathname.startsWith('/order/'));
      return <Link key={path} href={path} accessibilityState={{ selected: active }} style={[styles.link, { color: brand.primary, backgroundColor: active ? brand.primarySoft : '#fff' }]}>
        <Feather name={icon} size={18} color={brand.primary} />{'  '}{t(`storefront.desktop.${key}`)}
      </Link>;
    })}
  </View>;
}
const styles = StyleSheet.create({
  nav: { width: 240, flexShrink: 0, alignSelf: 'flex-start', padding: 18, gap: 7, backgroundColor: '#fff', borderRadius: 18, borderWidth: 1, borderColor: '#e5e7eb', marginTop: 24 },
  title: { fontSize: 19, fontWeight: '700', marginBottom: 12 },
  link: { minHeight: 44, paddingHorizontal: 12, paddingVertical: 12, borderRadius: 10, fontSize: 14, textDecorationLine: 'none' },
});
