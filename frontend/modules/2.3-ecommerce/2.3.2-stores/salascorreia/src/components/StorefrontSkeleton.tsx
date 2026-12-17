import { storeCopy as t } from '../storefront-copy';
import { StyleSheet, View } from 'react-native';
import { contentWidth, radii, spacing } from '../theme';
import { useSalasDesktop } from '../useSalasDesktop';
import { SalasDesktopSkeleton } from './SalasDesktopSkeleton';

const Block = ({ style }: { style: object }) => <View style={[styles.block, style]} />;

export function StorefrontSkeleton() {
  const desktop = useSalasDesktop();
  if (desktop) return <SalasDesktopSkeleton />;
  return <View style={styles.page} accessibilityRole="progressbar" accessibilityLabel="Cargando tienda">
    <View style={styles.header}>
      <Block style={styles.mark} />
      <View style={styles.headerCopy}><Block style={styles.name} /><Block style={styles.caption} /></View>
      <Block style={styles.action} />
    </View>
    <View style={styles.content}>
      <Block style={styles.hero} />
      <Block style={styles.search} />
      <View style={styles.heading}><Block style={styles.headingTitle} /><Block style={styles.headingLink} /></View>
      <View style={styles.row}>{[0, 1, 2].map(item => <Block key={item} style={styles.category} />)}</View>
      <View style={styles.heading}><Block style={styles.headingTitle} /><Block style={styles.headingLink} /></View>
      <View style={styles.row}>{[0, 1].map(item => <Block key={item} style={styles.product} />)}</View>
    </View>
    <View style={styles.nav}>{[0, 1, 2, 3].map(item => <Block key={item} style={styles.navItem} />)}</View>
  </View>;
}

const styles = StyleSheet.create({
  page: { flex: 1, backgroundColor: '#ffffff' },
  block: { backgroundColor: '#e9edf2' },
  header: { minHeight: 74, flexDirection: 'row', alignItems: 'center', gap: 10, paddingHorizontal: spacing.md, borderBottomWidth: 1, borderBottomColor: '#eef1f4' },
  mark: { width: 42, height: 42, borderRadius: 14 },
  headerCopy: { flex: 1, gap: 7 },
  name: { width: 126, height: 13, borderRadius: radii.pill },
  caption: { width: 88, height: 8, borderRadius: radii.pill },
  action: { width: 42, height: 42, borderRadius: 14 },
  content: { width: '100%', maxWidth: contentWidth, alignSelf: 'center', paddingHorizontal: spacing.md },
  hero: { height: 268, marginTop: spacing.md, borderRadius: 28 },
  search: { height: 56, marginTop: -28, marginHorizontal: 12, borderRadius: 18, backgroundColor: '#f5f7f9' },
  heading: { marginTop: 30, marginBottom: 14, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  headingTitle: { width: 156, height: 18, borderRadius: radii.pill },
  headingLink: { width: 58, height: 11, borderRadius: radii.pill },
  row: { flexDirection: 'row', gap: 10, overflow: 'hidden' },
  category: { width: 122, height: 128, borderRadius: 20 },
  product: { width: 270, height: 252, borderRadius: 22 },
  nav: { minHeight: 70, marginTop: 'auto', flexDirection: 'row', alignItems: 'center', justifyContent: 'space-around', borderTopWidth: 1, borderTopColor: '#eef1f4' },
  navItem: { width: 42, height: 10, borderRadius: radii.pill },
});


/** First-load order geometry; refreshes keep the existing cards visible. */
export function OrdersSkeleton() {
  return <View accessibilityRole="progressbar" accessibilityLabel="Cargando pedidos" style={{ gap: 14 }}>
    {[0, 1].map(item => <View key={item} style={{ backgroundColor: '#fff', padding: 16, borderRadius: 18, gap: 14 }}>
      <View style={{ flexDirection: 'row', gap: 12 }}><Block style={{ width: 44, height: 44, borderRadius: 14 }} /><View style={{ flex: 1, gap: 8 }}><Block style={{ width: '70%', height: 16, borderRadius: 5 }} /><Block style={{ width: '45%', height: 12, borderRadius: 5 }} /></View></View>
      <Block style={{ width: '100%', height: 56, borderRadius: 10 }} />
      <Block style={{ width: '100%', height: 36, borderRadius: 8 }} />
    </View>)}
  </View>;
}

/** Static placeholders avoid decorative loops while the private profile loads. */
export function ProfileSkeleton() {
  return <View accessibilityRole="progressbar" accessibilityLabel={t("storefront.c76fc8789fc926070d6e")} style={{ gap: 16 }}>
    <View style={{ padding: 16, borderRadius: 18, backgroundColor: '#fff', gap: 16 }}>
      <Block style={{ width: '50%', height: 24, borderRadius: 8 }}/>
      {[0, 1, 2].map(item => <View key={item} style={{ gap: 8 }}><Block style={{ width: '40%', height: 14, borderRadius: 6 }}/><Block style={{ width: '100%', height: 50, borderRadius: 12 }}/></View>)}
    </View>
    <Block style={{ width: '100%', height: 100, borderRadius: 18 }}/>
    <Block style={{ width: '100%', height: 52, borderRadius: 14 }}/>
  </View>;
}
