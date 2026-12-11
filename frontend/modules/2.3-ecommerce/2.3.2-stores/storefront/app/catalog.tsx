import { catalogPresentations, presentationLabel } from '@/standalone-presentations';
import Ionicons from '@expo/vector-icons/Ionicons';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { ComposedSearchResults } from '@/components/ComposedSearchResults';
import { ComposedStoreFrame } from '@/components/ComposedStoreFrame';
import { ProductImage } from '@/components/ProductImage';
import { variantImageUrl } from '@/types';
import { useMemo, useState } from 'react';
import { Keyboard, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { ProductCard } from '@/components/ProductCard';
import { resolveStorefrontLayout } from '@/storefront-layout';
import { SmartSearch } from '@/components/SmartSearch';
import { Pagination } from '@/components/Pagination';
import { Screen } from '@/components/Screen';
import { useStore } from '@/store/StoreProvider';
import { colors, radii, spacing } from '@/theme';
import { useLayoutWidth } from '@/useLayoutWidth';
import { useBrand } from '@/brand';
import { currencySymbol, storeCurrency } from '@/money';
import { matchesSmartSearch } from '@/smart-search';
import { categorySlugs, populatedRootCategories } from '@/catalog-groups';

type Sort = 'relevance' | 'priceAsc' | 'priceDesc' | 'name';
const sortOptions: [Sort, string][] = [['relevance', 'Relevancia'], ['priceAsc', 'Menor precio'], ['priceDesc', 'Mayor precio'], ['name', 'Nombre A-Z']];
const PAGE_SIZE = 12;
const effectivePrice = (product: { price: number; offer_price?: number }) => product.offer_price != null && product.offer_price < product.price ? product.offer_price : product.price;

export default function CatalogPage() {
  const params = useLocalSearchParams<{ category?: string; q?: string; search?: string; offers?: string; minPrice?: string; maxPrice?: string; brand?: string; availableOnly?: string }>();
  const router = useRouter();
  const width = useLayoutWidth();
  const theme = useBrand();
  const { catalog } = useStore();
  const previewLayout = resolveStorefrontLayout(catalog?.store.configuration?.storefrontLayout);
  const currency = storeCurrency(catalog);
  const [category, setCategory] = useState(params.category || '');
  const [requestedCategory, setRequestedCategory] = useState(params.category);
  if (params.category !== requestedCategory) {
    setRequestedCategory(params.category);
    setCategory(params.category || '');
  }
  const [query, setQuery] = useState(params.q || '');
  const [categoryQuery, setCategoryQuery] = useState('');
  const [requestedQuery, setRequestedQuery] = useState(params.q);
  if (params.q !== requestedQuery) {
    setRequestedQuery(params.q);
    setQuery(params.q || '');
  }
  const [sort, setSort] = useState<Sort>('relevance');
  const [brand, setBrand] = useState(params.brand || '');
  const [requestedBrand, setRequestedBrand] = useState(params.brand);
  if (params.brand !== requestedBrand) {
    setRequestedBrand(params.brand);
    setBrand(params.brand || '');
  }
  const [minPrice, setMinPrice] = useState(params.minPrice || '');
  const [requestedMinPrice, setRequestedMinPrice] = useState(params.minPrice);
  if (params.minPrice !== requestedMinPrice) {
    setRequestedMinPrice(params.minPrice);
    setMinPrice(params.minPrice || '');
  }
  const [maxPrice, setMaxPrice] = useState(params.maxPrice || '');
  const [requestedMaxPrice, setRequestedMaxPrice] = useState(params.maxPrice);
  if (params.maxPrice !== requestedMaxPrice) {
    setRequestedMaxPrice(params.maxPrice);
    setMaxPrice(params.maxPrice || '');
  }
  const [availableOnly, setAvailableOnly] = useState(params.availableOnly === '1');
  const [requestedAvailability, setRequestedAvailability] = useState(params.availableOnly);
  if (params.availableOnly !== requestedAvailability) {
    setRequestedAvailability(params.availableOnly);
    setAvailableOnly(params.availableOnly === '1');
  }
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [page, setPage] = useState(1);
  const categories = catalog?.categories;
  const discovery = catalog?.store.configuration?.discovery;
  const categoryTokens = useMemo(() => category.split(',').filter(Boolean), [category]);
  const parent = categoryTokens.length === 1 ? categories?.find(item => item.slug === categoryTokens[0])?.parent_slug : undefined;
  const mainCategory = categoryTokens.length === 1 ? parent || categoryTokens[0] : '';
  const subcategories = mainCategory ? (categories || []).filter(item => item.parent_slug === mainCategory) : [];
  const selectedCategorySlugs = useMemo(
    () => new Set(categoryTokens.flatMap(slug => [...categorySlugs(categories || [], slug)])),
    [categories, categoryTokens],
  );
  const rootCategories = useMemo(() => populatedRootCategories(catalog), [catalog]);
  const products = useMemo(() => {
    const term = query.trim().toLocaleLowerCase('es');
    const filtered = catalogPresentations(catalog?.products || []).filter(({details: product, product: parent, variant}) => {
      const matchesCategory = !category || Boolean(product.category_ref && selectedCategorySlugs.has(product.category_ref));
      const matchesQuery = !term || matchesSmartSearch(product, term, categories || [], discovery, variant, parent.name);
      const matchesOffers = params.offers !== '1' || effectivePrice(product) < product.price;
      const matchesBrand = !brand || product.brand_ref === brand;
      const matchesMinPrice = !minPrice || effectivePrice(product) >= Number(minPrice);
      const matchesPrice = !maxPrice || effectivePrice(product) <= Number(maxPrice);
      return matchesCategory && matchesQuery && matchesOffers && matchesBrand && matchesMinPrice && matchesPrice && (!availableOnly || product.available > 0);
    });
    if (sort === 'priceAsc') return filtered.sort((left, right) => effectivePrice(left.details) - effectivePrice(right.details));
    if (sort === 'priceDesc') return filtered.sort((left, right) => effectivePrice(right.details) - effectivePrice(left.details));
    if (sort === 'name') return filtered.sort((left, right) => previewLayout ? left.product.name.localeCompare(right.product.name, 'pt-PT') : left.details.name.localeCompare(right.details.name, 'es'));
    return filtered;
  }, [availableOnly, brand, catalog?.products, categories, category, discovery, maxPrice, minPrice, params.offers, previewLayout, query, selectedCategorySlugs, sort]);
  const brands = useMemo(() => [...new Set((catalog?.products || []).map(product => product.brand_ref).filter(Boolean))] as string[], [catalog?.products]);
  const layout = query.trim() ? previewLayout?.search : previewLayout?.category;
  const cardWidth = layout === 'list' ? '100%' : width < 520 ? '47%' : '31%';
  const activeFilterCount = Number(availableOnly) + Number(params.offers === '1') + Number(sort !== 'relevance') + Number(Boolean(brand)) + Number(Boolean(minPrice)) + Number(Boolean(maxPrice));
  const totalPages = Math.max(1, Math.ceil(products.length / PAGE_SIZE));
  const currentPage = Math.min(page, totalPages);
  const pagedProducts = products.slice((currentPage - 1) * PAGE_SIZE, currentPage * PAGE_SIZE);
  const changeCategory = (value: string) => { setCategory(value); setPage(1); };
  const changeQuery = (value: string) => { setQuery(value); setPage(1); };

  if (previewLayout?.search === 'results' && (params.search === '1' || params.q?.trim()) && catalog) {
    return <ComposedStoreFrame layout={previewLayout} background="#f7f7f7">
      <ComposedSearchResults query={query} ink={previewLayout.colors.background} products={pagedProducts}
        categories={catalog.categories ?? []} alphabetical={sort === 'name'} changeQuery={changeQuery}
        toggleOrder={() => { setSort(sort === 'name' ? 'relevance' : 'name'); setPage(1); }}
        showAll={() => {
          changeQuery('');
          setCategoryQuery('');
          changeCategory('');
          setSort('relevance');
          router.replace('/catalog');
        }} />
      {products.length > PAGE_SIZE && <Pagination page={currentPage} pageSize={PAGE_SIZE}
        totalItems={products.length} onPageChange={setPage} />}
    </ComposedStoreFrame>;
  }

  if (previewLayout && catalog) {
    const accent = theme.secondary;
    const title = categories?.find(item => item.slug === category)?.name || (query ? 'Pesquisa' : 'Catálogo');
    const description = previewLayout.categoryDescriptions?.[category];
    return <ComposedStoreFrame layout={previewLayout}>
      <View style={{backgroundColor: '#fff', padding: 22, alignItems: 'center', gap: 16, borderBottomLeftRadius: 16, borderBottomRightRadius: 16}}>
        <Text accessibilityRole="header" style={{color: previewLayout.colors.background, fontSize: 36, fontWeight: '900', textAlign: 'center'}}>{title.toLocaleUpperCase('pt-PT')}</Text>
        <View style={{width: 32, height: 4, borderRadius: 4, backgroundColor: previewLayout.colors.background}} />
      </View>
      <View style={{paddingHorizontal: 16, paddingTop: 20, gap: 16}}>
        {description && <Text style={{color: '#fff', fontSize: 14, lineHeight: 19}}>{description}</Text>}
        <View style={{ flexDirection: 'row', alignItems: 'center', alignSelf: 'flex-end', width: '100%', maxWidth: 178, gap: 6, marginTop: -12 }}>
          <SmartSearch presentation="compact-outline" value={previewLayout.search === 'results' ? categoryQuery : query}
            onChangeText={previewLayout.search === 'results' ? setCategoryQuery : changeQuery} onSearch={() => {
              Keyboard.dismiss();
              if (previewLayout.search === 'results') router.push({ pathname: '/catalog',
                params: { search: '1', q: categoryQuery.trim(), ...(category ? { category } : {}) } });
            }} placeholder="Procure algo no cardápio" />
          <Pressable accessibilityRole="link" accessibilityLabel="Métodos de pagamento" hitSlop={6}
            onPress={() => router.push('/payment-methods')}>
            <Ionicons name="wallet-outline" size={23} color="#fff" />
          </Pressable>
        </View>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.chips}>
          <FilterChip label="Todos" active={!category} onPress={() => changeCategory('')} />
          {rootCategories.map(item => <FilterChip key={item.slug} label={item.name} active={mainCategory === item.slug} onPress={() => changeCategory(item.slug)} />)}
        </ScrollView>
        <View style={{flexDirection:'row',flexWrap:'wrap',justifyContent:'space-between',rowGap: 20, paddingTop: 4}}>
          {pagedProducts.map(({product, variant}) => layout === 'list'
            ? <ProductCard key={product.id + ':' + (variant?.key || '')} product={product} standaloneVariant={variant} width="100%" row rowAccent={accent} />
            : <Pressable key={product.id + ':' + (variant?.key || '')} accessibilityRole="link"
                accessibilityLabel={`Ver ${product.name}`}
                onPress={() => router.push({pathname:'/product/[id]',params:{id:product.id,...(variant ? {presentation:variant.key} : {})}})}
                style={{width:'47%',gap:6,alignItems:'center'}}>
                <View style={{width:'100%',maxWidth: 160, aspectRatio: 1.32,borderRadius:9,borderWidth:2,borderColor:'#fff',overflow:'hidden'}}>
                  <ProductImage uri={variantImageUrl({product,variant})} style={{width:'100%',height:'100%'}} />
                </View>
                <Text numberOfLines={2} style={{color:'#fff',fontSize:14,lineHeight:19,minHeight:38,fontWeight:'800',textAlign:'center'}}>{product.name}</Text>
                <Text numberOfLines={1} style={{color:'#fff',fontSize:11,textAlign:'center'}}>{presentationLabel(product, variant)}</Text>
                <Text style={{color:'#fff',fontSize:11,borderWidth:1,borderColor:'#fff',borderRadius:16,paddingHorizontal:12,paddingVertical:5}}>Ver produto</Text>
              </Pressable>)}
        </View>
        {!products.length && <Text style={{color:'#fff'}}>Nenhum produto encontrado.</Text>}
        {products.length > PAGE_SIZE && <Pagination page={currentPage} pageSize={PAGE_SIZE} totalItems={products.length} onPageChange={setPage} />}
      </View>
    </ComposedStoreFrame>;
  }

  return <Screen>
    {previewLayout ? <View style={[styles.intro, {backgroundColor: previewLayout.colors.background, padding: 22, borderRadius: 18}]}><Text accessibilityRole="header" style={[styles.title, {color: "#fff"}]}>{rootCategories.find(item => item.slug === mainCategory)?.name || (query ? "Pesquisa" : "Catálogo")}</Text></View> :
    <View style={styles.intro}><Text style={[styles.eyebrow,{color:theme.primaryDark}]}>CATÁLOGO</Text><Text style={styles.title}>Encuentra lo que necesitas</Text><Text style={styles.subtitle}>Productos disponibles en esta tienda.</Text></View>}
    <View style={styles.searchRow}><SmartSearch value={query} onChangeText={changeQuery} placeholder="Buscar productos o marcas" /><Pressable style={[styles.filterButton,filtersOpen&&{backgroundColor:theme.primary}]} onPress={() => setFiltersOpen(open => !open)} accessibilityLabel="Abrir filtros"><Ionicons name="options-outline" size={21} color={filtersOpen ? colors.surface : colors.ink} />{activeFilterCount ? <View style={[styles.filterBadge,{backgroundColor:theme.secondary}]}><Text style={styles.filterBadgeText}>{activeFilterCount}</Text></View> : null}</Pressable></View>
    <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.chips}>
      <FilterChip label="Todos" active={!category} onPress={() => changeCategory('')} />
      {rootCategories.map(item => <FilterChip key={item.slug} label={item.name} active={categoryTokens.length === 1 && mainCategory === item.slug} onPress={() => changeCategory(item.slug)} />)}
    </ScrollView>
    {subcategories.length > 0 ? <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.chips}>
      <FilterChip label="Todas las subcategorías" active={!parent} onPress={() => changeCategory(mainCategory)} />
      {subcategories.map(item => <FilterChip key={item.slug} label={item.name} active={category === item.slug} onPress={() => changeCategory(item.slug)} />)}
    </ScrollView> : null}
    {filtersOpen ? <View style={styles.filterPanel}><Text style={styles.filterTitle}>Ordenar por</Text><View style={styles.sortOptions}>{sortOptions.map(([value, label]) => <FilterChip key={value} label={label} active={sort === value} onPress={() => { setSort(value); setPage(1); }} />)}</View>{brands.length?<><Text style={styles.filterTitle}>Marca</Text><ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.sortOptions}><FilterChip label="Todas" active={!brand} onPress={()=>{setBrand('');setPage(1);}}/>{brands.map(value=><FilterChip key={value} label={value} active={brand===value} onPress={()=>{setBrand(value);setPage(1);}}/>)}</ScrollView></>:null}<Text style={styles.filterTitle}>Rango de precio</Text><View style={styles.priceRange}><View style={styles.priceFilter}><Text style={styles.currency}>{currencySymbol(currency)}</Text><TextInput value={minPrice} onChangeText={value=>{setMinPrice(value.replace(/[^0-9.]/g,''));setPage(1);}} placeholder="Mínimo" keyboardType="decimal-pad" placeholderTextColor={colors.muted} style={styles.priceInput}/></View><Text style={styles.priceTo}>a</Text><View style={styles.priceFilter}><Text style={styles.currency}>{currencySymbol(currency)}</Text><TextInput value={maxPrice} onChangeText={value=>{setMaxPrice(value.replace(/[^0-9.]/g,''));setPage(1);}} placeholder="Máximo" keyboardType="decimal-pad" placeholderTextColor={colors.muted} style={styles.priceInput}/></View></View><Pressable style={styles.available} onPress={() => { setAvailableOnly(value => !value); setPage(1); }}><Ionicons name={availableOnly ? 'checkbox' : 'square-outline'} size={22} color={theme.primaryDark} /><Text style={styles.availableText}>Solo productos disponibles</Text></Pressable></View> : null}
    <View style={styles.results}><Text style={styles.resultCount}>{products.length} {products.length === 1 ? 'producto' : 'productos'}</Text>{activeFilterCount ? <Pressable onPress={() => { setSort('relevance'); setAvailableOnly(false); setBrand(''); setMinPrice(''); setMaxPrice(''); setPage(1); router.setParams({ offers: undefined, availableOnly: undefined, brand: undefined, minPrice: undefined, maxPrice: undefined }); }}><Text style={[styles.clear,{color:theme.primaryDark}]}>Limpiar filtros</Text></Pressable> : null}</View>
    {products.length ? <><View style={styles.products}>{pagedProducts.map(({product, variant}) => <ProductCard key={product.id + ':' + (variant?.key || '')} product={product} standaloneVariant={variant} width={cardWidth} />)}</View><Pagination page={currentPage} pageSize={PAGE_SIZE} totalItems={products.length} onPageChange={setPage} /></> : <View style={styles.empty}><Ionicons name="search-outline" size={38} color={theme.primary} /><Text style={styles.emptyTitle}>No encontramos productos</Text><Text style={styles.emptyText}>Prueba otra búsqueda o categoría.</Text></View>}
  </Screen>;
}

function FilterChip({ label, active, onPress }: { label: string; active: boolean; onPress: () => void }) {
  const brand=useBrand();
  return <Pressable accessibilityRole="button" accessibilityState={{ selected: active }} style={[styles.chip,active&&{borderColor:brand.primary,backgroundColor:brand.primary}]} onPress={onPress}><Text style={[styles.chipText, active && styles.chipTextActive]}>{label}</Text></Pressable>;
}

const styles = StyleSheet.create({
  intro: { paddingTop: 30, paddingBottom: 22 }, eyebrow: { color: colors.primaryDark, fontSize: 10, fontWeight: '800', letterSpacing: 1.2 }, title: { maxWidth: 350, marginTop: 6, color: '#202124', fontSize: 31, lineHeight: 34, fontWeight: '800', letterSpacing: -1.3 }, subtitle: { marginTop: 8, color: '#6B7280', fontSize: 13, lineHeight: 20 },
  searchRow: { flexDirection: 'row', gap: spacing.sm },
  filterButton: { width: 50, height: 50, alignItems: 'center', justifyContent: 'center', borderRadius: 16, backgroundColor: '#F7F8FA' }, filterButtonActive: { backgroundColor: colors.primary }, filterBadge: { position: 'absolute', top: -5, right: -5, minWidth: 19, height: 19, alignItems: 'center', justifyContent: 'center', borderRadius: 10, backgroundColor: colors.accent }, filterBadgeText: { color: colors.ink, fontSize: 9, fontWeight: '900' },
  chips: { gap: 8, paddingTop: 14, paddingBottom: 24, paddingRight: spacing.md }, chip: { minHeight: 36, justifyContent: 'center', paddingHorizontal: 14, borderWidth: 1, borderColor: '#E5E7EB', borderRadius: radii.pill, backgroundColor: colors.surface }, chipActive: { borderColor: colors.primary, backgroundColor: colors.primary }, chipText: { color: '#6B7280', fontSize: 10, fontWeight: '700' }, chipTextActive: { color: colors.surface },
  filterPanel: { gap: spacing.md, marginBottom: spacing.md, padding: spacing.md, borderWidth: 1, borderColor: colors.line, borderRadius: radii.md, backgroundColor: colors.surface }, filterTitle: { color: colors.ink, fontWeight: '900' }, sortOptions: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 }, priceRange: { flexDirection: 'row', alignItems: 'center', gap: 8 }, priceTo: { color: colors.muted, fontSize: 12 }, priceFilter:{flex:1,height:48,flexDirection:'row',alignItems:'center',paddingHorizontal:14,borderWidth:1,borderColor:colors.line,borderRadius:radii.md,backgroundColor:colors.canvas},currency:{color:colors.ink,fontWeight:'900'},priceInput:{flex:1,paddingHorizontal:8,color:colors.ink},available: { flexDirection: 'row', alignItems: 'center', gap: 9 }, availableText: { color: colors.text, fontSize: 13, fontWeight: '700' },
  results: { minHeight: 38, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' }, resultCount: { color: colors.muted, fontSize: 12 }, clear: { color: colors.primaryDark, fontSize: 12, fontWeight: '800' },
  products: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.md }, empty: { alignItems: 'center', marginTop: spacing.xl, padding: spacing.xl, borderRadius: radii.lg, backgroundColor: colors.surface }, emptyTitle: { marginTop: spacing.md, color: colors.ink, fontSize: 20, fontWeight: '900' }, emptyText: { marginTop: spacing.xs, color: colors.muted },
});
