import { ScrollView, StyleSheet, View } from 'react-native';
import { storeCopy as t } from '../storefront-copy';

const Block = ({ style }: { style: object }) => <View style={[styles.block, style]} />;

/** Reserve the desktop home geometry before catalog/branding arrive. */
export function SalasDesktopSkeleton() {
  return <ScrollView nativeID="salas-desktop-loading" accessibilityRole="progressbar" accessibilityLabel={t('storefront.desktop.loading')} contentContainerStyle={styles.page}>
    <View nativeID="salas-desktop-header" style={styles.header}>
      <View style={styles.bar}>
        <Block style={styles.name} />
        <View style={styles.links}>{[0, 1, 2].map(key => <Block key={key} style={styles.link} />)}</View>
        <Block style={styles.search} /><Block style={styles.icon} /><Block style={styles.account} />
      </View>
    </View>
    <View nativeID="salas-desktop-home-content" style={styles.content}>
      <Block style={styles.hero} />
      <View style={styles.categories}>{[0, 1, 2, 3, 4].map(key => <View key={key} style={styles.category}><Block style={styles.circle} /><Block style={styles.caption} /></View>)}</View>
      <Block style={styles.title} />
      <View style={styles.actions}><Block style={styles.pill} /><Block style={styles.pill} /></View>
      <View style={styles.products}>{[0, 1, 2, 3, 4, 5].map(key => <View key={key} style={styles.product}>
        <Block style={styles.image} /><View style={styles.copy}><Block style={styles.productName} /><Block style={styles.description} /><Block style={styles.price} /></View>
      </View>)}</View>
    </View>
  </ScrollView>;
}
const styles = StyleSheet.create({
  page: { flexGrow: 1, backgroundColor: '#f2f4f4', paddingBottom: 64 },
  block: { backgroundColor: '#e1e5e9', borderRadius: 10 },
  header: { minHeight: 120, backgroundColor: '#eaecec', justifyContent: 'center', paddingVertical: 22 },
  bar: { width: '100%', maxWidth: 1120, alignSelf: 'center', flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: 18 },
  name: { width: 150, height: 24 }, links: { flex: 1, minWidth: 230, flexDirection: 'row', gap: 20 }, link: { width: 64, height: 18 },
  search: { width: 210, height: 40, borderRadius: 24 }, icon: { width: 32, height: 32 }, account: { width: 262, height: 44, borderRadius: 24 },
  content: { width: '100%', maxWidth: 1120, alignSelf: 'center', paddingTop: 4 },
  hero: { height: 474, borderRadius: 24 },
  categories: { flexDirection: 'row', alignSelf: 'center', gap: 16, marginTop: -36, marginBottom: 64 },
  category: { width: 90, alignItems: 'center', gap: 10 }, circle: { width: 88, height: 88, borderRadius: 44, backgroundColor: '#d2d9df' }, caption: { width: 65, height: 14 },
  title: { width: 260, height: 36, marginBottom: 24 }, actions: { flexDirection: 'row', gap: 10, marginBottom: 48 }, pill: { width: 108, height: 42, borderRadius: 24 },
  products: { flexDirection: 'row', flexWrap: 'wrap', columnGap: 28, rowGap: 48 },
  product: { width: '30%', flexGrow: 1, flexDirection: 'row', gap: 16, minHeight: 120 },
  image: { width: 86, height: 86 }, copy: { flex: 1, gap: 12 }, productName: { width: '90%', height: 24 }, description: { width: '100%', height: 32 }, price: { width: 64, height: 16 },
});
