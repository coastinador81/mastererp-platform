import Ionicons from '@expo/vector-icons/Ionicons';
import { useRouter } from 'expo-router';
import { useMemo, useState } from 'react';
import { Image, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { Screen } from '@/components/Screen';
import { ProductCard } from '@/components/ProductCard';
import { ShoppingAssistant } from '@/components/ShoppingAssistant';
import { AppLoading } from '@/components/AppLoading';
import { SmartSearch } from '@/components/SmartSearch';
import { StoreWordmark } from '@/components/StoreWordmark';
import { useStore } from '@/store/StoreProvider';
import { spacing } from '@/theme';
import { uniqueProductPresentations } from '@/presentation-groups';
import { useBrand } from '@/brand';
import { populatedRootCategories, productsInCategory } from '@/catalog-groups';

const green = '#12362b';
const brightGreen = '#176b4a';
const lime = '#d9f34b';
const orange = '#ef8e32';
const visual = {
  market: 'https://images.unsplash.com/photo-1542838132-92c53300491e?auto=format&fit=crop&w=900&q=85',
  essentials: 'https://images.unsplash.com/photo-1586208958839-06c17cacdf08?auto=format&fit=crop&w=700&q=85',
  pasta: 'https://images.unsplash.com/photo-1551183053-bf91a1d81141?auto=format&fit=crop&w=700&q=85',
  breakfast: 'https://images.unsplash.com/photo-1506084868230-bb9d95c24759?auto=format&fit=crop&w=600&q=80',
  fruit: 'https://images.unsplash.com/photo-1573246123716-6b1782bfc499?auto=format&fit=crop&w=600&q=80',
  snacks: 'https://images.unsplash.com/photo-1566478989037-eec170784d0b?auto=format&fit=crop&w=500&q=80',
  drinks: 'https://images.unsplash.com/photo-1551024709-8f23befc6f87?auto=format&fit=crop&w=500&q=80',
  ready: 'https://images.unsplash.com/photo-1533777857889-4be7c70b33f7?auto=format&fit=crop&w=500&q=80',
} as const;
const categoryVisuals = [
  { terms: ['fresco', 'fruta', 'verdura', 'vegetal'], icon: 'leaf-outline', color: '#e7f5e9' },
  { terms: ['despensa', 'mercado', 'abarrote'], icon: 'basket-outline', color: '#fff0dc' },
  { terms: ['bebida', 'licor'], icon: 'water-outline', color: '#e5f3f8' },
  { terms: ['hogar', 'limpieza'], icon: 'home-outline', color: '#f0ebfb' },
  { terms: ['cuidado', 'belleza', 'personal'], icon: 'flower-outline', color: '#fdeaf0' },
  { terms: ['mascota', 'perro', 'gato'], icon: 'paw-outline', color: '#fff3cd' },
  { terms: ['pan', 'panaderia'], icon: 'restaurant-outline', color: '#fff0dc' },
  { terms: ['carne', 'pollo', 'pescado'], icon: 'nutrition-outline', color: '#fde9e5' },
  { terms: ['snack', 'antojo', 'dulce'], icon: 'fast-food-outline', color: '#fff3cd' },
  { terms: ['aceite', 'lubricante', 'motor', 'automotor'], icon: 'car-sport-outline', color: '#e8eef7' },
  { terms: ['repuesto', 'freno', 'bateria', 'caucho'], icon: 'construct-outline', color: '#f1eee7' },
  { terms: ['farmacia', 'salud', 'medicina'], icon: 'medical-outline', color: '#e8f5f2' },
  { terms: ['herramienta', 'ferreteria', 'construccion'], icon: 'hammer-outline', color: '#f4efe6' },
  { terms: ['ropa', 'moda', 'calzado'], icon: 'shirt-outline', color: '#f8eaf2' },
] as const;
const categoryVisual = (name: string, slug: string) => {
  const value = `${name} ${slug}`.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLocaleLowerCase('es');
  return categoryVisuals.find(item => item.terms.some(term => value.includes(term))) || { icon: 'grid-outline' as const, color: '#e7f5e9' };
};

export default function HomePage() {
  const router = useRouter();
  const brand = useBrand();
  const { catalog, loading, error, refreshCatalog } = useStore();
  const [query, setQuery] = useState('');
  const offers = catalog?.products.filter(product => product.available > 0 && product.offer_price != null && product.offer_price < product.price) ?? [];
  const products = uniqueProductPresentations(offers.length ? offers : catalog?.products ?? []).slice(0, 8);
  const categories = useMemo(() => populatedRootCategories(catalog), [catalog]);
  const discovery = catalog?.store.configuration?.discovery;
  const groceryHome = discovery?.profile === 'GROCERY' && discovery.homeTemplate === 'GROCERY_QUICK_SHOPPING';
  const nodeName = catalog?.store.nodes.find(node => node.id === catalog.store.node_id)?.name || catalog?.store.name || '';
  const heroImage = groceryHome ? visual.market : catalog?.products.find(product => product.available > 0 && product.image_url)?.image_url;
  const preferredCategory = (pattern: RegExp, excluded: string[] = []) =>
    categories.find(category => !excluded.includes(category.slug) && pattern.test(`${category.slug} ${category.name}`));
  const categoryImage = (slug: string, fallback: string) =>
    productsInCategory(catalog, slug).find(product => product.image_url)?.image_url || fallback;
  const primaryCampaign = preferredCategory(/frut|verdur|vegetal|fresc/i) || categories[0];
  const secondaryCampaign = preferredCategory(/hogar|personal|despensa|mascota/i, primaryCampaign ? [primaryCampaign.slug] : []) ||
    categories.find(category => category.slug !== primaryCampaign?.slug);
  const nightCategories = [
    preferredCategory(/postre|dulce|helado/i),
    preferredCategory(/bebida|gaseosa|licor/i),
    preferredCategory(/enlatado|salsa|untable/i),
    ...categories,
  ].filter((category, index, items) => category && items.findIndex(item => item?.slug === category.slug) === index).slice(0, 3);
  const nightEditorial = [
    { label: 'Antojos', detail: 'Para compartir o disfrutar.', image: visual.snacks },
    { label: 'Bebidas frías', detail: 'Para acompañar el momento.', image: visual.drinks },
    { label: 'Listo para comer', detail: 'Rápido, práctico y rico.', image: visual.ready },
  ];
  const quickCategories = categories.filter(category => !nightCategories.some(item => item?.slug === category.slug)).slice(0, 4);
  const mealCategory = preferredCategory(/arroz|pasta|comida|alimento/i) || quickCategories[0] || categories[0];
  const search = (value = query) => {
    const normalized = value.trim();
    if (normalized) router.push({ pathname: '/catalog', params: { q: normalized } });
    else router.push('/catalog');
  };
  const categorySearch = (slug: string) => router.push({ pathname: '/catalog', params: { category: slug } });
  if (loading && !catalog) return <Screen><AppLoading title="Cargando productos…" detail="Consultando precios y disponibilidad." /></Screen>;
  if (!catalog) return <Screen><View style={styles.loadError}><Ionicons name="cloud-offline-outline" size={34} color="#b42318" /><Text style={styles.error}>{error || 'No se pudo abrir la tienda.'}</Text><Pressable style={styles.retry} onPress={() => void refreshCatalog()}><Text style={styles.retryText}>Reintentar</Text></Pressable></View></Screen>;

  return <Screen>
    <View style={[styles.hero, { backgroundColor: brand.primarySoft }]}>
      <View style={styles.heroCopy}>
        <View style={[styles.eyebrow, { backgroundColor: '#ffffffcc' }]}><View style={[styles.dot, { backgroundColor: brand.secondary }]} /><Text style={[styles.eyebrowText, { color: brand.primaryDark }]}>{groceryHome ? 'Ofertas en tu nodo' : `Disponible en ${nodeName}`}</Text></View>
        <Text style={[styles.heroTitle, { color: brand.primaryInk }]}>{catalog.store.configuration?.headline || (groceryHome ? 'Compra lo que hace falta.' : `Compra en ${catalog.store.name}.`)}</Text>
        <Text style={[styles.heroDescription, { color: brand.primaryDark }]}>{groceryHome ? 'Productos frescos, esenciales y ofertas para resolver tu día.' : 'Consulta productos, precios y disponibilidad reales de esta tienda.'}</Text>
        <Pressable style={[styles.heroButton, { backgroundColor: brand.primary }]} onPress={() => router.push('/catalog')}><Text style={styles.heroButtonText}>Ver productos</Text></Pressable>
      </View>
      {heroImage ? <View style={styles.heroArt}>
        <Image source={{ uri: heroImage }} style={styles.heroImage} />
        <View style={[styles.heroFade, { backgroundColor: `${brand.primary}18` }]} />
      </View> : null}
    </View>
    <ShoppingAssistant />

    <View style={styles.searchBox}><SmartSearch value={query} onChangeText={setQuery} onSearch={() => search()} presentation="home" grocery={groceryHome} placeholder={groceryHome ? 'Arroz, leche o “pasta para 4 personas”' : 'Busca productos, marcas o categorías'} /></View>

    <SectionHeading title="Compra por categoría" subtitle="Encuentra rápido lo que buscas." action="Ver todas" onAction={() => router.push('/catalog')} />
    <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.categoryRow}>
      {categories.map(category => {
        const visual = categoryVisual(category.name, category.slug);
        return <Pressable key={category.slug} style={styles.category} onPress={() => categorySearch(category.slug)}>
          <View style={[styles.categoryIcon, { backgroundColor: category.image_url ? visual.color : brand.primarySoft }]}>{category.image_url ? <Image source={{ uri: category.image_url }} style={styles.categoryImage} /> : <Ionicons name={visual.icon} size={24} color={brand.primaryDark} />}</View><Text style={[styles.categoryLabel, { color: brand.primaryInk }]} numberOfLines={2}>{category.name}</Text>
        </Pressable>;
      })}
    </ScrollView>

    {groceryHome && (primaryCampaign || secondaryCampaign) ? <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.campaignRow}>
      {primaryCampaign ? <Campaign eyebrow="DESCUBRE HOY" title={primaryCampaign.name} description={`Productos disponibles en ${nodeName}.`} image={categoryImage(primaryCampaign.slug, visual.market)} tone="fresh" button="Comprar ahora" onPress={() => categorySearch(primaryCampaign.slug)} /> : null}
      {offers.length ? <Campaign eyebrow="AHORRA HOY" title="Ofertas disponibles" description={`${offers.length} productos con precio especial.`} image={offers.find(product => product.image_url)?.image_url || visual.essentials} tone="essentials" button="Ver ofertas" onPress={() => router.push('/offers')} /> : secondaryCampaign ? <Campaign eyebrow="PARA TU DÍA" title={secondaryCampaign.name} description={`Explora lo disponible en ${nodeName}.`} image={categoryImage(secondaryCampaign.slug, visual.essentials)} tone="essentials" button="Ver productos" onPress={() => categorySearch(secondaryCampaign.slug)} /> : null}
    </ScrollView> : null}

    <SectionHeading title={offers.length ? 'Ofertas disponibles' : 'Productos disponibles'} subtitle={`Productos y precios publicados por ${catalog.store.name}.`} action="Ver todo" onAction={() => router.push(offers.length ? '/offers' : '/catalog')} />
    <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.productRow}>
      {products.map(product => <ProductCard key={product.id} product={product} width={158} featured />)}
      {!products.length ? <Text style={styles.emptyProducts}>No hay productos disponibles por ahora.</Text> : null}
    </ScrollView>

    {groceryHome ? <>{nightCategories.length ? <View style={styles.night}>
      <View style={styles.nightHeader}><View style={styles.nightOrbit} /><View style={styles.nightOrbitInner} /><View style={styles.nightCopy}><Text style={styles.nightEyebrowText}>DISPONIBLE HASTA TARDE</Text><Text style={styles.nightTitle}>{catalog.store.name} <Text style={styles.nightTitleAccent}>de noche</Text></Text><Text style={styles.nightDescription}>Antojos, bebidas y soluciones rápidas cuando no quieres dar tantas vueltas.</Text></View><View style={styles.nightBadge}><View style={styles.nightDot} /><Text style={styles.nightBadgeText}>Entrega rápida</Text></View></View>
      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.nightLinks}>{nightCategories.map((category, index) => category ? <Pressable key={category.slug} style={styles.nightLink} onPress={() => categorySearch(category.slug)}><Text style={styles.nightLinkTitle}>{nightEditorial[index].label}</Text><Text style={styles.nightLinkText}>{nightEditorial[index].detail}</Text><Image source={{ uri: nightEditorial[index].image }} style={styles.nightLinkImage} /><View style={styles.nightLinkButton}><Text style={styles.nightLinkButtonText}>Ver productos</Text></View></Pressable> : null)}</ScrollView>
      {nightCategories[0] ? <View style={styles.nightBanner}><View style={{ flex: 1 }}><Text style={styles.nightBannerTitle}>¿Noche de películas?</Text><Text style={styles.nightBannerHint}>Arma tu combo de snacks y bebidas en minutos.</Text></View><Pressable style={styles.nightBannerButton} onPress={() => categorySearch(nightCategories[0]!.slug)}><Text style={styles.nightBannerButtonText}>Armar mi combo</Text></Pressable></View> : null}
    </View> : null}

    {quickCategories.length ? <><SectionHeading title="Compra rápido" subtitle="Categorías disponibles hoy." />
    <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.shelfGrid}>{quickCategories.map((category, index) => <Pressable key={category.slug} style={styles.shelfCard} onPress={() => categorySearch(category.slug)}><Image source={{ uri: categoryImage(category.slug, [visual.pasta, visual.breakfast, visual.market, visual.fruit][index]) }} style={styles.shelfImage} /><View style={styles.shelfShade} /><View style={styles.shelfCopy}><Text style={styles.shelfEyebrow}>DISPONIBLE AHORA</Text><Text style={styles.shelfTitle}>{category.name}</Text><View style={styles.shelfButton}><Text style={styles.shelfButtonText}>Ver productos</Text></View></View></Pressable>)}</ScrollView></> : null}

    {mealCategory ? <View style={styles.meal}>
      <View style={styles.mealCopy}><Text style={styles.mealStamp}>RESUELVE TU COMPRA</Text><Text style={styles.mealTitle}>{mealCategory.name}, sin dar tantas vueltas.</Text><Text style={styles.mealDescription}>Encuentra productos disponibles en tu nodo y arma tu compra.</Text><Pressable style={styles.mealButton} onPress={() => categorySearch(mealCategory.slug)}><Text style={styles.mealButtonText}>Ver productos</Text></Pressable></View>
      <View style={styles.mealVisual}><Image source={{ uri: categoryImage(mealCategory.slug, visual.pasta) }} style={styles.mealImage} /><View style={styles.mealFade} /></View>
    </View> : null}</> : null}

    <View style={styles.footer}><View><StoreWordmark name={catalog.store.name} footer /><Text style={styles.footerText}>{groceryHome ? 'Tu mercado de última milla' : 'Compra en línea'}</Text></View><Text style={styles.footerNode}>{nodeName}</Text></View>
  </Screen>;
}

function SectionHeading({ title, subtitle, action, onAction }: { title: string; subtitle?: string; action?: string; onAction?: () => void }) {
  const brand = useBrand();
  return <View style={styles.sectionHeading}><View style={{ flex: 1 }}><Text style={[styles.sectionTitle, { color: brand.primaryInk }]}>{title}</Text>{subtitle ? <Text style={styles.sectionSubtitle}>{subtitle}</Text> : null}</View>{action && onAction ? <Pressable onPress={onAction} hitSlop={8}><Text style={[styles.sectionAction, { color: brand.primary }]}>{action}</Text></Pressable> : null}</View>;
}

function Campaign({ eyebrow, title, description, image, tone, button, onPress }: { eyebrow: string; title: string; description: string; image: string; tone: 'fresh' | 'essentials'; button: string; onPress: () => void }) {
  return <Pressable style={[styles.campaign, tone === 'fresh' ? styles.campaignFresh : styles.campaignEssentials]} onPress={onPress}><Image source={{ uri: image }} style={styles.campaignImage} /><View style={styles.campaignCopy}><Text style={[styles.campaignEyebrow, tone === 'essentials' && styles.campaignEyebrowDark]}>{eyebrow}</Text><Text style={[styles.campaignTitle, tone === 'essentials' && styles.campaignLight]}>{title}</Text><Text style={[styles.campaignDescription, tone === 'essentials' && styles.campaignMutedLight]}>{description}</Text><View style={[styles.campaignAction, tone === 'essentials' && styles.campaignActionLime]}><Text style={[styles.campaignActionText, tone === 'essentials' && styles.campaignActionTextDark]}>{button}</Text></View></View></Pressable>;
}

const styles = StyleSheet.create({
  hero: { minHeight: 202, marginTop: 4, overflow: 'hidden', borderRadius: 20, backgroundColor: '#b8e9bd', flexDirection: 'row' }, heroCopy: { flex: 1.13, zIndex: 2, paddingLeft: 18, paddingVertical: 19, justifyContent: 'center' }, eyebrow: { alignSelf: 'flex-start', paddingHorizontal: 8, paddingVertical: 6, borderRadius: 999, backgroundColor: '#f1ffe3', flexDirection: 'row', alignItems: 'center', gap: 6 }, dot: { width: 7, height: 7, borderRadius: 4, backgroundColor: orange }, eyebrowText: { color: '#286243', fontSize: 10, fontWeight: '800' }, heroTitle: { maxWidth: 210, marginTop: 8, color: '#173426', fontSize: 29, lineHeight: 29, fontWeight: '900', letterSpacing: -1.7 }, heroDescription: { maxWidth: 190, marginTop: 7, color: '#426151', fontSize: 12, lineHeight: 16 }, heroButton: { minHeight: 35, alignSelf: 'flex-start', marginTop: 11, paddingHorizontal: 12, borderRadius: 10, backgroundColor: brightGreen, alignItems: 'center', justifyContent: 'center' }, heroButtonText: { color: '#fff', fontSize: 11, fontWeight: '900' }, heroArt: { flex: .87, position: 'relative', overflow: 'hidden' }, heroImage: { position: 'absolute', inset: 0, width: '100%', height: '100%', resizeMode: 'cover' }, heroFade: { position: 'absolute', inset: 0, backgroundColor: '#b8e9bd35' },
  searchBox: { marginTop: 13 },
  sectionHeading: { marginTop: 22, marginBottom: 10, flexDirection: 'row', alignItems: 'center', gap: 8 }, sectionTitle: { color: green, fontSize: 16, fontWeight: '900', letterSpacing: -0.3 }, sectionSubtitle: { marginTop: 3, color: '#707d74', fontSize: 9 }, sectionAction: { color: brightGreen, fontSize: 9, fontWeight: '800' }, categoryRow: { gap: 10, paddingRight: 6 }, category: { width: 82, alignItems: 'center', gap: 6 }, categoryIcon: { width: 54, height: 54, overflow: 'hidden', alignItems: 'center', justifyContent: 'center', borderRadius: 18, backgroundColor: '#e7f5e9' }, categoryImage: { width: '100%', height: '100%', resizeMode: 'cover' }, categoryLabel: { minHeight: 26, color: green, fontSize: 9, fontWeight: '700', textAlign: 'center' },
  campaignRow: { marginTop: 15, gap: 10, paddingRight: 6 }, campaign: { width: 236, minHeight: 142, overflow: 'hidden', borderRadius: 16 }, campaignFresh: { backgroundColor: '#f6a56d' }, campaignEssentials: { backgroundColor: '#173d42' }, campaignImage: { position: 'absolute', right: -8, bottom: -8, width: '55%', height: '100%', resizeMode: 'cover', opacity: .76, borderTopLeftRadius: 60 }, campaignCopy: { width: '67%', padding: 17, zIndex: 2 }, campaignEyebrow: { alignSelf: 'flex-start', paddingHorizontal: 7, paddingVertical: 4, overflow: 'hidden', borderRadius: 999, backgroundColor: '#ffffff85', color: '#5b281a', fontSize: 8, fontWeight: '900', letterSpacing: .6 }, campaignEyebrowDark: { color: '#e8ff95', backgroundColor: '#ffffff20' }, campaignTitle: { marginTop: 7, color: '#5b281a', fontSize: 18, lineHeight: 18, fontWeight: '900', letterSpacing: -.6 }, campaignDescription: { minHeight: 30, marginTop: 5, color: '#673925', fontSize: 10, lineHeight: 13 }, campaignLight: { color: '#fff' }, campaignMutedLight: { color: '#c9e5dc' }, campaignAction: { alignSelf: 'flex-start', marginTop: 8, paddingHorizontal: 9, paddingVertical: 8, borderRadius: 9, backgroundColor: '#6f331f' }, campaignActionLime: { backgroundColor: lime }, campaignActionText: { color: '#fff', fontSize: 9, fontWeight: '900' }, campaignActionTextDark: { color: '#17362c' },
  productRow: { gap: 9, paddingRight: 6, paddingBottom: 5 }, emptyProducts: { padding: 14, color: '#68766d', fontSize: 10 },
  meal: { minHeight: 208, marginTop: 28, overflow: 'hidden', borderRadius: 22, backgroundColor: '#f3a65b', flexDirection: 'row' }, mealCopy: { flex: 1.08, zIndex: 2, padding: 20, justifyContent: 'center' }, mealStamp: { color: '#82421b', fontSize: 8, fontWeight: '900', letterSpacing: .7 }, mealTitle: { marginTop: 7, color: '#5f321b', fontSize: 22, lineHeight: 23, fontWeight: '900', letterSpacing: -1 }, mealDescription: { marginTop: 7, color: '#70421d', fontSize: 10, lineHeight: 14 }, mealButton: { alignSelf: 'flex-start', marginTop: 11, paddingHorizontal: 10, paddingVertical: 9, borderRadius: 9, backgroundColor: '#6c361b' }, mealButtonText: { color: '#fff', fontSize: 9, fontWeight: '900' }, mealVisual: { flex: .92, position: 'relative' }, mealImage: { position: 'absolute', inset: 0, width: '100%', height: '100%', resizeMode: 'cover' }, mealFade: { position: 'absolute', inset: 0, backgroundColor: '#f3a65b22' },
  night: { marginTop: 20, paddingTop: 0, overflow: 'hidden', borderRadius: 22, backgroundColor: green }, nightHeader: { minHeight: 168, overflow: 'hidden', paddingHorizontal: 22, paddingTop: 25, paddingBottom: 15, flexDirection: 'row', alignItems: 'flex-start', justifyContent: 'space-between' }, nightOrbit: { position: 'absolute', width: 260, height: 260, right: -55, top: -165, borderWidth: 24, borderColor: '#3e785344', borderRadius: 130 }, nightOrbitInner: { position: 'absolute', width: 210, height: 210, right: -28, top: -148, borderWidth: 2, borderColor: '#d9f34b55', borderRadius: 105 }, nightCopy: { flex: 1, zIndex: 1 }, nightEyebrowText: { color: lime, fontSize: 9, fontWeight: '900', letterSpacing: 1.1 }, nightTitle: { marginTop: 7, color: '#fff', fontSize: 38, lineHeight: 39, fontWeight: '900', letterSpacing: -1.9 }, nightTitleAccent: { color: '#ffc36e', fontSize: 17, fontStyle: 'italic', letterSpacing: 0 }, nightDescription: { maxWidth: 245, marginTop: 8, color: '#d7e9d9', fontSize: 11, lineHeight: 16 }, nightBadge: { position: 'absolute', right: 15, bottom: 16, zIndex: 2, paddingHorizontal: 10, paddingVertical: 8, borderRadius: 999, backgroundColor: lime, flexDirection: 'row', alignItems: 'center', gap: 6 }, nightDot: { width: 7, height: 7, borderRadius: 4, backgroundColor: orange }, nightBadgeText: { color: '#173d2d', fontSize: 9, fontWeight: '900' }, nightLinks: { gap: 10, paddingHorizontal: 14, paddingBottom: 14 }, nightLink: { width: 175, minHeight: 188, overflow: 'hidden', padding: 15, borderRadius: 16, backgroundColor: '#fafff8' }, nightLinkTitle: { color: '#173f30', fontSize: 17, fontWeight: '900' }, nightLinkText: { marginTop: 4, color: '#61766a', fontSize: 10 }, nightLinkImage: { position: 'absolute', right: -4, bottom: -12, width: '68%', height: 115, resizeMode: 'cover', borderTopLeftRadius: 24 }, nightLinkButton: { position: 'absolute', left: 15, bottom: 13, zIndex: 2, paddingHorizontal: 8, paddingVertical: 7, borderRadius: 8, backgroundColor: lime }, nightLinkButtonText: { color: '#1d4938', fontSize: 9, fontWeight: '900' }, nightBanner: { minHeight: 92, marginHorizontal: 14, marginBottom: 14, padding: 16, borderRadius: 14, backgroundColor: '#f4d49a', flexDirection: 'row', alignItems: 'center', gap: 8 }, nightBannerTitle: { color: '#244932', fontSize: 18, fontWeight: '900' }, nightBannerHint: { marginTop: 3, color: '#43624d', fontSize: 10, lineHeight: 13 }, nightBannerButton: { minHeight: 50, maxWidth: 105, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 12, paddingVertical: 9, borderRadius: 12, backgroundColor: brightGreen }, nightBannerButtonText: { color: '#fff', fontSize: 10, lineHeight: 14, fontWeight: '900', textAlign: 'center' },
  shelfGrid: { gap: 11, paddingRight: 6, paddingBottom: 4 }, shelfCard: { width: 158, minHeight: 164, overflow: 'hidden', borderRadius: 17, backgroundColor: green }, shelfImage: { position: 'absolute', inset: 0, width: '100%', height: '100%', resizeMode: 'cover' }, shelfShade: { position: 'absolute', inset: 0, backgroundColor: '#172c2470' }, shelfCopy: { position: 'absolute', left: 12, right: 12, bottom: 11 }, shelfEyebrow: { color: '#fff', fontSize: 8, fontWeight: '900', letterSpacing: .6 }, shelfTitle: { marginTop: 3, color: '#fff', fontSize: 16, fontWeight: '900' }, shelfButton: { alignSelf: 'flex-start', marginTop: 7, paddingHorizontal: 8, paddingVertical: 7, borderRadius: 8, backgroundColor: '#fff' }, shelfButtonText: { color: '#1b4935', fontSize: 9, fontWeight: '900' },
  footer: { minHeight: 70, marginTop: 24, marginBottom: -76, paddingVertical: 14, borderTopWidth: 1, borderTopColor: '#e7ece7', flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 12 }, footerText: { marginTop: 2, color: '#758078', fontSize: 10 }, footerNode: { maxWidth: 150, color: '#758078', fontSize: 10, textAlign: 'right' },
  loadError: { minHeight: 320, alignItems: 'center', justifyContent: 'center', padding: spacing.xl }, error: { maxWidth: 300, marginTop: spacing.sm, color: '#b42318', textAlign: 'center' }, retry: { marginTop: spacing.md, paddingHorizontal: spacing.lg, paddingVertical: 12, borderRadius: 12, backgroundColor: brightGreen }, retryText: { color: '#fff', fontWeight: '800' },
});
