import Feather from '@expo/vector-icons/Feather';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { storeCopy as t } from '../storefront-copy';
import { useReducedMotion } from './useReducedMotion';
import Ionicons from '@expo/vector-icons/Ionicons';
import { useRouter } from 'expo-router';
import { useEffect, useMemo, useState } from 'react';
import { Animated, LayoutAnimation, Modal, Platform, Pressable, ScrollView, StyleSheet, Text, TextInput, UIManager, View } from 'react-native';
import { useStore } from '../store/StoreProvider';
import { colors, radii } from '../theme';
import { useBrand } from '../brand';
import { StoreWordmark } from './StoreWordmark';
import { categorySlugs, populatedRootCategories } from '../catalog-groups';
import type { Category } from '../types';
import { storefrontConfig } from '../config';
import { shoppingAisles } from '../shopping-aisles.mjs';
import { AisleMenuCards } from './AisleMenuCards';

const emptyCategories: Category[] = [];

const sectionMatches: { label: string; match: RegExp }[] = [
  { label: 'Frescos', match: /fresco|fruta|verdura|fresh|yogur|helado|l[aá]cteo|huevo|carne|pollo/i },
  { label: 'Despensa', match: /despensa|abarrote|pantry|harina|mezclas?(?:\s|$)|aceite|margarina|arroz|ketchup|mayonesa|vinagre|molido|grano|at[uú]n|pepito|sardina|ole[ií]na/i },
  { label: 'Bebidas', match: /bebida|beverage|agua|mezclador|jugo|t[eé]|malta|cerveza|sangr[ií]a|vino|espumante/i },
  { label: 'Hogar', match: /hogar|limpieza|home|lavaplatos|limpiador|multiuso|detergente|suavizante|jab[oó]n|perro|gato|mascota/i },
  { label: 'Cuidado personal', match: /cuidado|personal|higiene|dental|shampoo|acondicionador|capilar|afeitadora|afeitar|desodorante|toalla sanitaria|crema|perfume|hilo dental|cepillo/i },
];

type MenuCategory = { key: string; menuLabel: string; categorySlugs: string[]; subcategories: Category[] };

export function HeaderMenu({ compact = false }: { compact?: boolean }) {
  const insets = useSafeAreaInsets();
  const reducedMotion = useReducedMotion();
  const router = useRouter();
  const brand = useBrand();
  const { catalog, selectedNode, selectNode, loading } = useStore();
  const showAisles = Platform.OS === 'web' && process.env.EXPO_PUBLIC_STOREFRONT_AISLES_PREVIEW === 'true' && storefrontConfig.domain === 'tienda-dev.uonify.com';
  const aisles = useMemo(() => showAisles && catalog ? shoppingAisles(catalog) : [], [showAisles, catalog]);
  const [open, setOpen] = useState(false);
  const [expandedCategory, setExpandedCategory] = useState('');
  const [selectedCategory, setSelectedCategory] = useState('');
  const [selectedSubcategory, setSelectedSubcategory] = useState('');
  const [filtersOpen, setFiltersOpen] = useState(true);
  const [minPrice, setMinPrice] = useState('');
  const [maxPrice, setMaxPrice] = useState('');
  const [offersOnly, setOffersOnly] = useState(false);
  const [availableOnly, setAvailableOnly] = useState(false);
  const [selectedBrand, setSelectedBrand] = useState('');

  const categories = catalog?.categories ?? emptyCategories;
  const roots = useMemo(() => populatedRootCategories(catalog), [catalog]);
  const menuCategories = useMemo(() => {
    const used = new Set<string>();
    const preferred = sectionMatches.flatMap(section => {
      const matchedRoots = roots.filter(item => !used.has(item.slug) && section.match.test(`${item.name} ${item.slug}`));
      if (!matchedRoots.length) return [];
      matchedRoots.forEach(item => used.add(item.slug));
      const subcategories = matchedRoots.length > 1
        ? matchedRoots
        : categories.filter(item => item.parent_slug === matchedRoots[0].slug);
      return [{ key: `group:${section.label}`, menuLabel: section.label, categorySlugs: matchedRoots.map(item => item.slug), subcategories }];
    });
    const remaining = roots.filter(item => !used.has(item.slug)).map(item => ({
      key: item.slug,
      menuLabel: item.name,
      categorySlugs: [item.slug],
      subcategories: categories.filter(child => child.parent_slug === item.slug),
    }));
    if (compact) return roots.map(item => ({ key: item.slug, menuLabel: item.name,
      categorySlugs: [item.slug], subcategories: categories.filter(child => child.parent_slug === item.slug) }));
    return [...preferred, ...remaining];
  }, [categories, roots, compact]);

  const scopedSlugs = useMemo(() => {
    const slugs = selectedSubcategory ? [selectedSubcategory] : selectedCategory.split(',').filter(Boolean);
    return slugs.length ? new Set(slugs.flatMap(slug => [...categorySlugs(categories, slug)])) : null;
  }, [categories, selectedCategory, selectedSubcategory]);
  const brands = useMemo(() => [...new Set((catalog?.products || [])
    .filter(product => !scopedSlugs || Boolean(product.category_ref && scopedSlugs.has(product.category_ref)))
    .map(product => product.brand_ref?.trim())
    .filter((value): value is string => Boolean(value)))].sort((a, b) => a.localeCompare(b, 'es')), [catalog?.products, scopedSlugs]);

  const [slide] = useState(() => new Animated.Value(0));
  useEffect(() => {
    if (!open) return;
    const animation = Animated.timing(slide, { toValue: 1, duration: reducedMotion ? 0 : 220, useNativeDriver: true });
    animation.start();
    return () => animation.stop();
  }, [open, reducedMotion, slide]);
  const close = () => {
    Animated.timing(slide, { toValue: 0, duration: reducedMotion ? 0 : 200, useNativeDriver: true })
      .start(({ finished }) => { if (finished) setOpen(false); });
  };
  const navigate = (path: string) => { close(); router.push(path); };
  const toggleCategory = (category: MenuCategory) => {
    if (Platform.OS !== 'web') UIManager.setLayoutAnimationEnabledExperimental?.(true);
    if (!reducedMotion) LayoutAnimation.configureNext(LayoutAnimation.Presets.easeInEaseOut);
    const canExpand = category.subcategories.length > 0;
    const nextOpen = canExpand && expandedCategory !== category.key ? category.key : '';
    setExpandedCategory(nextOpen);
    setSelectedCategory(category.categorySlugs.join(','));
    setSelectedSubcategory('');
    setSelectedBrand('');
  };
  const apply = () => {
    const params = new URLSearchParams();
    const category = selectedSubcategory || selectedCategory;
    if (category) params.set('category', category);
    if (offersOnly) params.set('offers', '1');
    if (availableOnly) params.set('availableOnly', '1');
    if (minPrice.trim()) params.set('minPrice', minPrice.trim());
    if (maxPrice.trim()) params.set('maxPrice', maxPrice.trim());
    if (selectedBrand) params.set('brand', selectedBrand);
    close();
    router.push(`/catalog${params.size ? `?${params.toString()}` : ''}`);
  };

  return <>
    <Pressable style={[styles.trigger, compact && styles.compactTrigger]} onPress={() => setOpen(true)} accessibilityRole="button" accessibilityState={{ expanded: open }} accessibilityLabel={t("storefront.a6ee7a8dda85af85f3a3")}>
      <>{compact ? <Feather name="menu" size={16} color={brand.primaryDark} /> : <Ionicons name="menu" size={24} color={colors.ink} />}</>
    </Pressable>
    <Modal visible={open} transparent animationType="none" onRequestClose={close}>
      <View style={styles.backdrop}>
        <Pressable style={StyleSheet.absoluteFill} onPress={close} accessibilityLabel={t("storefront.35c05555b4334949248b")} />
        <Animated.View style={[styles.drawer, showAisles && styles.aisleDrawer, { paddingTop: Math.max(12, insets.top), paddingBottom: insets.bottom, transform: [{ translateX: slide.interpolate({ inputRange: [0, 1], outputRange: [-440, 0] }) }] }]}>
          <View style={styles.heading}>
            <View style={styles.logo}><StoreWordmark name={catalog?.store.name || ''} /></View>
            <Pressable style={styles.close} onPress={close} accessibilityRole="button" accessibilityLabel={t("storefront.35c05555b4334949248b")}>
              <Ionicons name="close" size={22} color={brand.primaryDark} />
            </Pressable>
          </View>
          {showAisles ? <ScrollView style={styles.scroll} contentContainerStyle={styles.aisleContent}>
            <AisleMenuCards aisles={aisles} onSelect={pasillo => {
              close();
              router.push({ pathname: '/', params: { pasillo } });
            }} />
          </ScrollView> : <>
          <ScrollView style={styles.scroll} contentContainerStyle={styles.content} showsVerticalScrollIndicator={false} keyboardShouldPersistTaps="handled">
            <Text style={[styles.sectionTitle, { color: brand.primary }]}>{t("storefront.4c31ea4285ff6f8842fe")}</Text>
            <View style={styles.shortcuts}>
              <Shortcut label={t("storefront.2afd777d0be50a70e0ad")} icon="home-outline" onPress={() => navigate('/')} />
              {compact ? <Shortcut label={t("storefront.fb7c1fdd8e3036e7a36d")} icon="grid-outline" onPress={() => navigate('/catalog')} /> : <Shortcut label="Ofertas" icon="pricetag-outline" onPress={() => navigate('/offers')} />}
              <Shortcut label={t("storefront.f72d78bc7d7d76b059ad")} icon="person-outline" onPress={() => navigate('/account')} />
            </View>

            {compact && (catalog?.store.nodes?.length || 0) > 1 && <View style={styles.categoryHeading}>
              <Text style={[styles.sectionTitle, { color: brand.primary }]}>{t("storefront.b3b86f56bb16956b8036")}</Text>
              {catalog?.store.nodes.map(node => <Pressable key={node.id} disabled={loading} accessibilityRole="button" accessibilityState={{ selected: node.id === selectedNode, disabled: loading }} style={styles.categoryRow} onPress={() => { close(); void selectNode(node.id); }}>
                <Text style={styles.categoryText}>{node.name}</Text>{node.id === selectedNode && <Ionicons name="checkmark" size={18} color={brand.primary} />}
              </Pressable>)}
            </View>}

            <Text style={[styles.sectionTitle, styles.categoryHeading, { color: brand.primary }]}>{t("storefront.dec515faf8f80661a6be")}</Text>
            {menuCategories.length ? menuCategories.map(category => {
              const expanded = expandedCategory === category.key;
              const canExpand = category.subcategories.length > 0;
              const selected = selectedCategory === category.categorySlugs.join(',');
              return <View key={category.key} style={styles.categoryGroup}>
                <Pressable style={[styles.categoryRow, selected && styles.categorySelected]} onPress={() => toggleCategory(category)} accessibilityRole="button" accessibilityState={canExpand ? { expanded } : { selected }}>
                  <Text style={[styles.categoryText, selected && { color: brand.primaryDark }]}>{category.menuLabel}</Text>
                  {canExpand ? <Ionicons name={expanded ? 'chevron-up' : 'chevron-down'} size={18} color={brand.primaryDark} /> : null}
                </Pressable>
                {expanded && canExpand ? <View style={styles.subcategoryList}>
                  <Pressable style={[styles.subcategory, !selectedSubcategory && styles.subcategorySelected]} onPress={() => setSelectedSubcategory('')} accessibilityRole="button" accessibilityState={{ selected: !selectedSubcategory }}>
                    <Text style={[styles.subcategoryText, !selectedSubcategory && { color: brand.primaryDark }]}>{t("storefront.5ce8cca613d4327397f7")}</Text>
                  </Pressable>
                  {category.subcategories.map(subcategory => <Pressable key={subcategory.slug} style={[styles.subcategory, selectedSubcategory === subcategory.slug && styles.subcategorySelected]} onPress={() => setSelectedSubcategory(subcategory.slug)} accessibilityRole="button" accessibilityState={{ selected: selectedSubcategory === subcategory.slug }}>
                    <Text style={[styles.subcategoryText, selectedSubcategory === subcategory.slug && { color: brand.primaryDark }]}>{subcategory.name}</Text>
                  </Pressable>)}
                </View> : null}
              </View>;
            }) : <Text style={styles.empty}>Las categorías estarán disponibles cuando cargue el catálogo.</Text>}

            <View style={styles.filterHeadingRow}>
              <Text style={[styles.sectionTitle, { color: brand.primary }]}>{t("storefront.844127ae54e40501847a")}</Text>
              <Pressable onPress={() => { if (!reducedMotion) LayoutAnimation.configureNext(LayoutAnimation.Presets.easeInEaseOut); setFiltersOpen(value => !value); }} accessibilityRole="button" accessibilityState={{ expanded: filtersOpen }} accessibilityLabel={filtersOpen ? 'Ocultar filtros' : 'Mostrar filtros'}>
                <Ionicons name={filtersOpen ? 'chevron-up' : 'chevron-down'} size={19} color={brand.primaryDark} />
              </Pressable>
            </View>
            {filtersOpen ? <View style={styles.filters}>
              {!selectedCategory ? <Text style={styles.helper}>Filtros generales. Elige una categoría para limitar marcas.</Text> : null}
              <Text style={styles.filterLabel}>{t("storefront.70a17eb76c844491a302")}</Text>
              <View style={styles.priceRow}>
                <TextInput value={minPrice} onChangeText={value => setMinPrice(value.replace(/[^0-9.,]/g, '').replace(',', '.'))} keyboardType="decimal-pad" placeholder={t("storefront.625d2c409d2fe30b768f")} placeholderTextColor={colors.muted} style={styles.priceInput} accessibilityLabel={t("storefront.558eaa1841df88176bfb")} />
                <Text style={styles.priceSeparator}>a</Text>
                <TextInput value={maxPrice} onChangeText={value => setMaxPrice(value.replace(/[^0-9.,]/g, '').replace(',', '.'))} keyboardType="decimal-pad" placeholder={t("storefront.a43ff52429d8e097080c")} placeholderTextColor={colors.muted} style={styles.priceInput} accessibilityLabel={t("storefront.36ae7e7135434ffaf60d")} />
              </View>
              <Toggle label={t("storefront.fe9ef27614974f8329b7")} value={offersOnly} onPress={() => setOffersOnly(value => !value)} />
              <Toggle label={t("storefront.5acc873335e1bb45cfaa")} value={availableOnly} onPress={() => setAvailableOnly(value => !value)} />
              {brands.length ? <>
                <Text style={styles.filterLabel}>{t("storefront.a465549ed18b5286329e")}</Text>
                <View style={styles.brandList}>
                  <Pressable style={[styles.brandChip, !selectedBrand && styles.brandChipActive]} onPress={() => setSelectedBrand('')} accessibilityRole="button" accessibilityState={{ selected: !selectedBrand }}><Text style={[styles.brandText, !selectedBrand && {color:brand.primary}]}>{t("storefront.2c906059786a37c3aba4")}</Text></Pressable>
                  {brands.map(value => <Pressable key={value} style={[styles.brandChip, selectedBrand === value && styles.brandChipActive]} onPress={() => setSelectedBrand(value)} accessibilityRole="button" accessibilityState={{ selected: selectedBrand === value }}><Text style={[styles.brandText, selectedBrand === value && {color:brand.primary}]}>{value}</Text></Pressable>)}
                </View>
              </> : <Text style={styles.helper}>No hay marcas para los productos de esta selección.</Text>}
            </View> : null}
          </ScrollView>
          <View style={styles.footer}>
            <Pressable style={[styles.apply, { backgroundColor: brand.primary }]} onPress={apply} accessibilityRole="button" accessibilityLabel={t("storefront.694b722074e1cf6466ca")}>
              <Text style={[styles.applyText, { color: brand.onPrimary }]}>{t("storefront.694b722074e1cf6466ca")}</Text>
              <Ionicons name="arrow-forward" size={18} color={brand.onPrimary} />
            </Pressable>
          </View>
          </>}
        </Animated.View>
      </View>
    </Modal>
  </>;
}

function Shortcut({ label, icon, onPress }: { label: string; icon: React.ComponentProps<typeof Ionicons>['name']; onPress: () => void }) {
  const brand = useBrand();
  return <Pressable style={styles.shortcut} onPress={onPress} accessibilityRole="button"><Ionicons name={icon} size={19} color={brand.primaryDark} /><Text style={[styles.shortcutText, { color: brand.primary }]}>{label}</Text></Pressable>;
}

function Toggle({ label, value, onPress }: { label: string; value: boolean; onPress: () => void }) {
  const brand = useBrand();
  return <Pressable style={styles.toggle} onPress={onPress} accessibilityRole="checkbox" accessibilityState={{ checked: value }}><Ionicons name={value ? 'checkbox' : 'square-outline'} size={21} color={brand.primaryDark} /><Text style={styles.toggleText}>{label}</Text></Pressable>;
}

const styles = StyleSheet.create({
  trigger: { width: 40, height: 40, alignItems: 'center', justifyContent: 'center', borderRadius: 13 },
  compactTrigger: { width: 32, minHeight: 44, borderRadius: 0 },
  backdrop: { flex: 1, alignItems: 'flex-start', backgroundColor: '#20212466' },
  drawer: { width: '90%', maxWidth: 396, height: '100%', paddingTop: 12, backgroundColor: '#fff', shadowColor: '#061b0e', shadowOpacity: .2, shadowRadius: 20, shadowOffset: { width: 8, height: 0 }, elevation: 16 },
  aisleDrawer: { width: '90%', maxWidth: 396, alignSelf: 'flex-start' },
  aisleContent: { paddingHorizontal: 16, paddingTop: 12, paddingBottom: 20 },
  heading: { minHeight: 82, position:'relative', flexDirection: 'row', alignItems: 'center', justifyContent: 'center', paddingHorizontal: 0, borderBottomWidth: 1, borderBottomColor: '#E5E7EB' },
  logo: { flex: 1, minWidth: 0, alignItems: 'center', justifyContent:'center' },
  close: { position:'absolute',top:3,right:6,width:30,height:30,alignItems: 'center', justifyContent: 'center', borderRadius: 21, backgroundColor: '#F7F8FA' },
  scroll: { flex: 1 }, content: { paddingHorizontal: 18, paddingTop: 20, paddingBottom: 22 },
  sectionTitle: { color: '#003B71', fontSize: 16, fontWeight: '900' },
  shortcuts: { flexDirection: 'row', gap: 10, marginTop: 12 },
  shortcut: { flex: 1, minWidth: 0, minHeight: 64, flexDirection: 'column', justifyContent: 'center', alignItems: 'center', gap: 10, paddingHorizontal: 13, borderRadius: 14, backgroundColor: '#F7F8FA' },
  shortcutText: { color: '#003B71', textAlign: 'center', fontSize: 12, fontWeight: '800' },
  categoryHeading: { marginTop: 25, marginBottom: 9 },
  categoryGroup: { borderBottomWidth: 1, borderBottomColor: '#E5E7EB' },
  categoryRow: { minHeight: 52, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 11, borderRadius: 12 },
  categorySelected: { backgroundColor: '#F7F8FA' },
  categoryText: { color: '#202124', fontSize: 14, fontWeight: '700' },
  subcategoryList: { paddingLeft: 14, paddingBottom: 8 },
  subcategory: { minHeight: 40, justifyContent: 'center', paddingHorizontal: 12, borderRadius: 10 },
  subcategorySelected: { backgroundColor: '#F7F8FA' },
  subcategoryText: { color: '#6B7280', fontSize: 13, fontWeight: '600' },
  filterHeadingRow: { marginTop: 22, minHeight: 48, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 2 },
  filters: { gap: 13, paddingTop: 3, paddingBottom: 6 },
  helper: { color: '#6B7280', fontSize: 12, lineHeight: 18 },
  filterLabel: { marginTop: 2, color: '#202124', fontSize: 13, fontWeight: '800' },
  priceRow: { flexDirection: 'row', alignItems: 'center', gap: 9 },
  priceInput: { flex: 1, height: 44, paddingHorizontal: 12, borderWidth: 1, borderColor: '#E5E7EB', borderRadius: 12, color: '#202124', backgroundColor: '#fff' },
  priceSeparator: { color: '#6B7280', fontSize: 12, fontWeight: '600' },
  toggle: { minHeight: 42, flexDirection: 'row', alignItems: 'center', gap: 9 },
  toggleText: { color: '#202124', fontSize: 13, fontWeight: '600' },
  brandList: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  brandChip: { minHeight: 34, justifyContent: 'center', paddingHorizontal: 12, borderWidth: 1, borderColor: '#E5E7EB', borderRadius: radii.pill, backgroundColor: '#fff' },
  brandChipActive: { borderColor: '#FFC928', backgroundColor: '#F7F8FA' },
  brandText: { color: '#6B7280', fontSize: 11, fontWeight: '700' },
  brandTextActive: { color: '#003B71' },
  empty: { marginTop: 10, color: '#6B7280', fontSize: 13, lineHeight: 19 },
  footer: { paddingHorizontal: 18, paddingTop: 12, paddingBottom: 18, borderTopWidth: 1, borderTopColor: '#E5E7EB', backgroundColor: '#fff' },
  apply: { minHeight: 52, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 9, borderRadius: 15 },
  applyText: { fontSize: 15, fontWeight: '900' },
});
