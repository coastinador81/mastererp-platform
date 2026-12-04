import Ionicons from '@expo/vector-icons/Ionicons';
import { useRouter } from 'expo-router';
import { useMemo, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { Screen } from '@/components/Screen';
import { ProductCard } from '@/components/ProductCard';
import { AppLoading } from '@/components/AppLoading';
import { useStore } from '@/store/StoreProvider';
import { spacing } from '@/theme';
import { useBrand } from '@/brand';
import { formatStoreMoney, storeCurrency } from '@/money';
import { cartLinePrice } from '@/types';
import { uniqueProductPresentations } from '@/presentation-groups';

const green = '#12362b';
const brightGreen = '#176b4a';
const lime = '#d9f34b';
const orange = '#ef8e32';
const categories = [
  { label: 'Frescos', icon: 'leaf-outline', color: '#eaf5df' },
  { label: 'Despensa', icon: 'basket-outline', color: '#f7edda' },
  { label: 'Bebidas', icon: 'water-outline', color: '#e4f1f5' },
  { label: 'Hogar', icon: 'home-outline', color: '#eee9f7' },
  { label: 'Cuidado personal', icon: 'flower-outline', color: '#fae9ec' },
  { label: 'Mascotas', icon: 'paw-outline', color: '#f7eedf' },
] as const;
const shelves = [
  { title: 'Pasta cremosa', detail: 'Todo para resolver el almuerzo', query: 'pasta', icon: 'restaurant-outline', color: '#f8e6d7' },
  { title: 'Desayuno listo', detail: 'Empieza el día sin complicarte', query: 'desayuno', icon: 'sunny-outline', color: '#fff2ce' },
  { title: 'Canasta verde', detail: 'Frescos de tu tienda', query: 'verduras', icon: 'leaf-outline', color: '#e6f2df' },
  { title: 'Fruta de temporada', detail: 'Mira lo disponible hoy', query: 'frutas', icon: 'nutrition-outline', color: '#f9e6df' },
] as const;

export default function HomePage() {
  const router = useRouter();
  const brand = useBrand();
  const { catalog, loading, error, refreshCatalog, cart } = useStore();
  const [query, setQuery] = useState('');
  const money = (price: number) => formatStoreMoney(price, storeCurrency(catalog));
  const count = cart.reduce((total, line) => total + line.quantity, 0);
  const offers = catalog?.products.filter(product => product.available > 0 && product.offer_price != null && product.offer_price < product.price) ?? [];
  const products = useMemo(() => uniqueProductPresentations(offers.length ? offers : catalog?.products ?? []).slice(0, 8), [catalog?.products, offers.length]);
  const search = (value = query) => {
    const normalized = value.trim();
    if (normalized) router.push({ pathname: '/catalog', params: { q: normalized } });
    else router.push('/catalog');
  };
  const categorySearch = (label: string) => {
    const found = catalog?.categories.find(item => item.name.toLocaleLowerCase() === label.toLocaleLowerCase());
    router.push(found ? { pathname: '/catalog', params: { category: found.slug } } : { pathname: '/catalog', params: { q: label } });
  };
  if (loading && !catalog) return <Screen><AppLoading title="Cargando productos…" detail="Consultando precios y disponibilidad." /></Screen>;
  if (!catalog) return <Screen><View style={styles.loadError}><Ionicons name="cloud-offline-outline" size={34} color="#b42318" /><Text style={styles.error}>{error || 'No se pudo abrir la tienda.'}</Text><Pressable style={styles.retry} onPress={() => void refreshCatalog()}><Text style={styles.retryText}>Reintentar</Text></Pressable></View></Screen>;

  return <Screen>
    <View style={[styles.promoStrip, { backgroundColor: green }]}>
      <Ionicons name="flash-outline" size={14} color={lime} />
      <Text style={styles.promoText}>Ofertas en productos esenciales</Text>
      <Text style={styles.promoTag}>HOY</Text>
    </View>

    <View style={styles.hero}>
      <View style={styles.heroCopy}>
        <View style={styles.eyebrow}><View style={styles.dot} /><Text style={styles.eyebrowText}>TU MERCADO, MÁS FÁCIL</Text></View>
        <Text style={styles.heroTitle}>Compra lo que hace falta.</Text>
        <Text style={styles.heroDescription}>Frescos, esenciales y ofertas para resolver tu día.</Text>
        <Pressable style={styles.heroButton} onPress={() => router.push('/catalog')}><Text style={styles.heroButtonText}>Ver productos</Text><Ionicons name="arrow-forward" size={16} color={green} /></Pressable>
      </View>
      <View style={styles.heroArt}>
        <View style={styles.heroCircle}><Ionicons name="basket" size={58} color={green} /></View>
        <View style={styles.heroOffer}><Text style={styles.heroOfferSmall}>AHORRA HOY</Text><Text style={styles.heroOfferBig}>Hasta 20%</Text><Text style={styles.heroOfferSmall}>en esenciales</Text></View>
      </View>
    </View>

    <View style={styles.searchBox}>
      <View style={styles.searchTitleRow}><Text style={styles.searchTitle}>¿Qué necesitas hoy?</Text><Ionicons name="search-outline" size={19} color={brightGreen} /></View>
      <Text style={styles.searchHint}>Busca un producto o cuéntanos qué quieres preparar.</Text>
      <View style={styles.searchInputRow}><Ionicons name="search-outline" size={18} color="#7a8a80" /><TextInput value={query} onChangeText={setQuery} onSubmitEditing={() => search()} returnKeyType="search" placeholder="Arroz, leche o pasta para 4 personas" placeholderTextColor="#87938c" style={styles.searchInput} accessibilityLabel="Buscar productos o ingredientes" /><Pressable style={styles.searchButton} onPress={() => search()} accessibilityLabel="Buscar"><Ionicons name="arrow-forward" size={18} color="#fff" /></Pressable></View>
      <Text style={styles.searchFoot}>También puedes buscar los ingredientes de un plato.</Text>
    </View>

    <SectionHeading title="Compra por categoría" subtitle="Encuentra rápido lo que buscas." action="Ver todas" onAction={() => router.push('/catalog')} />
    <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.categoryRow}>
      {categories.map(category => <Pressable key={category.label} style={styles.category} onPress={() => categorySearch(category.label)}>
        <View style={[styles.categoryIcon, { backgroundColor: category.color }]}><Ionicons name={category.icon} size={25} color={green} /></View><Text style={styles.categoryLabel} numberOfLines={2}>{category.label}</Text>
      </Pressable>)}
    </ScrollView>

    <View style={styles.campaignRow}>
      <Campaign title="Mercado fresco" description="Frutas y verduras para hoy." icon="leaf-outline" color="#e9f1dc" button="Ver frescos" onPress={() => categorySearch('Frescos')} />
      <Campaign title="Esenciales en oferta" description="Ahorra en lo de todos los días." icon="pricetag-outline" color="#f9ead9" button="Ver ofertas" onPress={() => router.push('/offers')} />
    </View>

    <SectionHeading title={offers.length ? 'Ofertas y esenciales' : 'Esenciales para hoy'} subtitle="Productos y precios disponibles en tu nodo." action="Ver todo" onAction={() => router.push(offers.length ? '/offers' : '/catalog')} />
    <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.productRow}>
      {products.map(product => <ProductCard key={product.id} product={product} width={164} featured />)}
      {!products.length ? <Text style={styles.emptyProducts}>No hay productos disponibles por ahora.</Text> : null}
    </ScrollView>

    <View style={styles.night}>
      <View style={styles.nightHeader}><View style={styles.nightCopy}><View style={styles.nightEyebrow}><View style={styles.nightDot} /><Text style={styles.nightEyebrowText}>DISPONIBLE HASTA TARDE</Text></View><Text style={styles.nightTitle}>Tumandaito <Text style={{ color: lime }}>de noche</Text></Text><Text style={styles.nightDescription}>Antojos, bebidas frías y algo rico para comer.</Text></View><Ionicons name="moon-outline" size={32} color={orange} /></View>
      <View style={styles.nightLinks}>{['Antojos', 'Bebidas frías', 'Listo para comer'].map((label, index) => <Pressable key={label} style={styles.nightLink} onPress={() => search(label)}><Ionicons name={index === 0 ? 'fast-food-outline' : index === 1 ? 'beer-outline' : 'restaurant-outline'} size={20} color={lime} /><Text style={styles.nightLinkText}>{label}</Text><Ionicons name="chevron-forward" size={15} color="#b9c9bf" /></Pressable>)}</View>
      <View style={styles.nightBanner}><View style={{ flex: 1 }}><Text style={styles.nightBannerTitle}>¿Noche de películas?</Text><Text style={styles.nightBannerHint}>Encuentra snacks y bebidas en un solo lugar.</Text></View><Pressable style={styles.nightBannerButton} onPress={() => search('snacks bebidas')}><Text style={styles.nightBannerButtonText}>Armar combo</Text></Pressable></View>
    </View>

    <SectionHeading title="Compra rápido" subtitle="Ideas para resolver hoy." />
    <View style={styles.shelfGrid}>{shelves.map((shelf, index) => <View key={shelf.title} style={styles.shelfCard}><View style={[styles.shelfIcon, { backgroundColor: shelf.color }]}><Ionicons name={shelf.icon} size={24} color={index === 2 ? brightGreen : green} /></View><Text style={styles.shelfTitle}>{shelf.title}</Text><Text style={styles.shelfDetail}>{shelf.detail}</Text><Pressable style={styles.shelfButton} onPress={() => search(shelf.query)}><Text style={styles.shelfButtonText}>Ver productos</Text><Ionicons name="arrow-forward" size={14} color={brightGreen} /></Pressable></View>)}</View>

    <Pressable style={styles.cartSummary} onPress={() => router.push('/cart')}><View style={styles.cartIcon}><Ionicons name="bag-handle-outline" size={20} color={green} /></View><View style={{ flex: 1 }}><Text style={styles.cartTitle}>Tu carrito</Text><Text style={styles.cartHint}>{count ? `${count} ${count === 1 ? 'producto' : 'productos'} listos para revisar` : 'Empieza a agregar tus productos'}</Text></View><Text style={styles.cartTotal}>{money(cart.reduce((sum, line) => sum + cartLinePrice(line) * line.quantity, 0))}</Text><Ionicons name="chevron-forward" size={17} color="#78877e" /></Pressable>
  </Screen>;
}

function SectionHeading({ title, subtitle, action, onAction }: { title: string; subtitle?: string; action?: string; onAction?: () => void }) {
  return <View style={styles.sectionHeading}><View style={{ flex: 1 }}><Text style={styles.sectionTitle}>{title}</Text>{subtitle ? <Text style={styles.sectionSubtitle}>{subtitle}</Text> : null}</View>{action && onAction ? <Pressable onPress={onAction} hitSlop={8}><Text style={styles.sectionAction}>{action}</Text></Pressable> : null}</View>;
}

function Campaign({ title, description, icon, color, button, onPress }: { title: string; description: string; icon: 'leaf-outline' | 'pricetag-outline'; color: string; button: string; onPress: () => void }) {
  return <Pressable style={[styles.campaign, { backgroundColor: color }]} onPress={onPress}><Ionicons name={icon} size={21} color={green} /><Text style={styles.campaignTitle}>{title}</Text><Text style={styles.campaignDescription}>{description}</Text><View style={styles.campaignAction}><Text style={styles.campaignActionText}>{button}</Text><Ionicons name="arrow-forward" size={13} color={brightGreen} /></View></Pressable>;
}

const styles = StyleSheet.create({
  promoStrip: { minHeight: 34, marginTop: 8, paddingHorizontal: 12, borderRadius: 10, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 7 }, promoText: { color: '#fff', fontSize: 10, fontWeight: '700' }, promoTag: { color: green, backgroundColor: lime, overflow: 'hidden', paddingHorizontal: 6, paddingVertical: 3, borderRadius: 5, fontSize: 8, fontWeight: '900' },
  hero: { minHeight: 194, marginTop: 12, padding: 16, overflow: 'hidden', borderRadius: 18, backgroundColor: '#f0f4e8', flexDirection: 'row', alignItems: 'center' }, heroCopy: { flex: 1.2, zIndex: 1 }, eyebrow: { flexDirection: 'row', alignItems: 'center', gap: 6 }, dot: { width: 7, height: 7, borderRadius: 4, backgroundColor: brightGreen }, eyebrowText: { color: brightGreen, fontSize: 8, fontWeight: '900', letterSpacing: 1 }, heroTitle: { maxWidth: 220, marginTop: 9, color: green, fontSize: 24, lineHeight: 27, fontWeight: '900', letterSpacing: -0.7 }, heroDescription: { maxWidth: 220, marginTop: 7, color: '#55645a', fontSize: 10, lineHeight: 15 }, heroButton: { minHeight: 35, alignSelf: 'flex-start', marginTop: 12, paddingHorizontal: 11, borderRadius: 9, backgroundColor: lime, flexDirection: 'row', alignItems: 'center', gap: 7 }, heroButtonText: { color: green, fontSize: 10, fontWeight: '900' }, heroArt: { flex: 0.8, height: 158, alignItems: 'center', justifyContent: 'center' }, heroCircle: { width: 104, height: 104, alignItems: 'center', justifyContent: 'center', borderRadius: 52, backgroundColor: '#d9e8ce' }, heroOffer: { position: 'absolute', right: -9, bottom: 4, padding: 8, borderRadius: 10, backgroundColor: orange, transform: [{ rotate: '5deg' }] }, heroOfferSmall: { color: '#fff', fontSize: 7, fontWeight: '800' }, heroOfferBig: { color: '#fff', fontSize: 14, lineHeight: 18, fontWeight: '900' },
  searchBox: { marginTop: 12, padding: 13, borderRadius: 15, backgroundColor: '#fff', borderWidth: 1, borderColor: '#e7ece7' }, searchTitleRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' }, searchTitle: { color: green, fontSize: 15, fontWeight: '900' }, searchHint: { marginTop: 3, color: '#69766e', fontSize: 9 }, searchInputRow: { minHeight: 44, marginTop: 10, paddingLeft: 10, paddingRight: 4, borderWidth: 1, borderColor: '#e1e8e1', borderRadius: 11, flexDirection: 'row', alignItems: 'center', gap: 8 }, searchInput: { flex: 1, minWidth: 0, color: green, fontSize: 10, outlineStyle: 'none' } as never, searchButton: { width: 34, height: 34, alignItems: 'center', justifyContent: 'center', borderRadius: 9, backgroundColor: brightGreen }, searchFoot: { marginTop: 7, color: '#748078', fontSize: 8 },
  sectionHeading: { marginTop: 22, marginBottom: 10, flexDirection: 'row', alignItems: 'center', gap: 8 }, sectionTitle: { color: green, fontSize: 16, fontWeight: '900', letterSpacing: -0.3 }, sectionSubtitle: { marginTop: 3, color: '#707d74', fontSize: 9 }, sectionAction: { color: brightGreen, fontSize: 9, fontWeight: '800' }, categoryRow: { gap: 10, paddingRight: 6 }, category: { width: 82, alignItems: 'center', gap: 6 }, categoryIcon: { width: 54, height: 54, alignItems: 'center', justifyContent: 'center', borderRadius: 18 }, categoryLabel: { minHeight: 26, color: green, fontSize: 9, fontWeight: '700', textAlign: 'center' },
  campaignRow: { marginTop: 15, flexDirection: 'row', gap: 9 }, campaign: { flex: 1, minHeight: 126, padding: 11, borderRadius: 14 }, campaignTitle: { marginTop: 7, color: green, fontSize: 11, fontWeight: '900' }, campaignDescription: { minHeight: 26, marginTop: 3, color: '#56645a', fontSize: 8, lineHeight: 12 }, campaignAction: { marginTop: 6, flexDirection: 'row', alignItems: 'center', gap: 4 }, campaignActionText: { color: brightGreen, fontSize: 8, fontWeight: '900' },
  productRow: { gap: 9, paddingRight: 6, paddingBottom: 5 }, emptyProducts: { padding: 14, color: '#68766d', fontSize: 10 },
  night: { marginTop: 20, padding: 14, borderRadius: 17, backgroundColor: green }, nightHeader: { flexDirection: 'row', alignItems: 'flex-start', justifyContent: 'space-between' }, nightCopy: { flex: 1 }, nightEyebrow: { flexDirection: 'row', alignItems: 'center', gap: 6 }, nightDot: { width: 6, height: 6, borderRadius: 3, backgroundColor: orange }, nightEyebrowText: { color: '#cad8ce', fontSize: 7, fontWeight: '800', letterSpacing: 0.8 }, nightTitle: { marginTop: 5, color: '#fff', fontSize: 19, fontWeight: '900' }, nightDescription: { maxWidth: 240, marginTop: 4, color: '#c7d4cc', fontSize: 9, lineHeight: 14 }, nightLinks: { marginTop: 12, flexDirection: 'row', gap: 6 }, nightLink: { flex: 1, minHeight: 58, paddingHorizontal: 7, paddingVertical: 8, borderWidth: 1, borderColor: '#345447', borderRadius: 11, backgroundColor: '#1b4435', alignItems: 'center', justifyContent: 'center', gap: 4 }, nightLinkText: { color: '#fff', fontSize: 7, fontWeight: '700', textAlign: 'center' }, nightBanner: { marginTop: 10, padding: 10, borderRadius: 10, backgroundColor: '#214637', flexDirection: 'row', alignItems: 'center', gap: 8 }, nightBannerTitle: { color: lime, fontSize: 10, fontWeight: '900' }, nightBannerHint: { marginTop: 2, color: '#d4dfd8', fontSize: 7, lineHeight: 11 }, nightBannerButton: { paddingHorizontal: 9, paddingVertical: 8, borderRadius: 8, backgroundColor: orange }, nightBannerButtonText: { color: '#fff', fontSize: 8, fontWeight: '900' },
  shelfGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 }, shelfCard: { width: '48%', minHeight: 137, padding: 10, borderWidth: 1, borderColor: '#e8ede8', borderRadius: 13, backgroundColor: '#fff' }, shelfIcon: { width: 34, height: 34, alignItems: 'center', justifyContent: 'center', borderRadius: 11 }, shelfTitle: { marginTop: 7, color: green, fontSize: 10, fontWeight: '900' }, shelfDetail: { minHeight: 22, marginTop: 3, color: '#6d7970', fontSize: 8, lineHeight: 11 }, shelfButton: { minHeight: 25, marginTop: 6, flexDirection: 'row', alignItems: 'center', gap: 4 }, shelfButtonText: { color: brightGreen, fontSize: 8, fontWeight: '900' },
  cartSummary: { minHeight: 58, marginTop: 18, marginBottom: 10, paddingHorizontal: 11, paddingVertical: 8, borderWidth: 1, borderColor: '#e6ebe6', borderRadius: 13, flexDirection: 'row', alignItems: 'center', gap: 9, backgroundColor: '#fff' }, cartIcon: { width: 36, height: 36, alignItems: 'center', justifyContent: 'center', borderRadius: 11, backgroundColor: '#eaf2e5' }, cartTitle: { color: green, fontSize: 10, fontWeight: '900' }, cartHint: { marginTop: 2, color: '#718077', fontSize: 8 }, cartTotal: { color: green, fontSize: 10, fontWeight: '900' },
  loadError: { minHeight: 320, alignItems: 'center', justifyContent: 'center', padding: spacing.xl }, error: { maxWidth: 300, marginTop: spacing.sm, color: '#b42318', textAlign: 'center' }, retry: { marginTop: spacing.md, paddingHorizontal: spacing.lg, paddingVertical: 12, borderRadius: 12, backgroundColor: brightGreen }, retryText: { color: '#fff', fontWeight: '800' },
});
