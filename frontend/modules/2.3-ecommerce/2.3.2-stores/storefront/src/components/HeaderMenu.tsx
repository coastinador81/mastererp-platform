import Ionicons from '@expo/vector-icons/Ionicons';
import { useRouter } from 'expo-router';
import { useMemo, useState } from 'react';
import { LayoutAnimation, Modal, Platform, Pressable, ScrollView, StyleSheet, Text, TextInput, UIManager, View } from 'react-native';
import { useStore } from '../store/StoreProvider';
import { colors, radii } from '../theme';
import { useBrand } from '../brand';
import { StoreWordmark } from './StoreWordmark';
import { categorySlugs, populatedRootCategories } from '../catalog-groups';
import type { Category } from '../types';

const emptyCategories: Category[] = [];

const sectionMatches: { label: string; match: RegExp }[] = [
  { label: 'Frescos', match: /fresco|fruta|verdura|fresh|yogur|helado|l[aá]cteo|huevo|carne|pollo/i },
  { label: 'Despensa', match: /despensa|abarrote|pantry|harina|mezclas?(?:\s|$)|aceite|margarina|arroz|ketchup|mayonesa|vinagre|molido|grano|at[uú]n|pepito|sardina|ole[ií]na/i },
  { label: 'Bebidas', match: /bebida|beverage|agua|mezclador|jugo|t[eé]|malta|cerveza|sangr[ií]a|vino|espumante/i },
  { label: 'Hogar', match: /hogar|limpieza|home|lavaplatos|limpiador|multiuso|detergente|suavizante|jab[oó]n|perro|gato|mascota/i },
  { label: 'Cuidado personal', match: /cuidado|personal|higiene|dental|shampoo|acondicionador|capilar|afeitadora|afeitar|desodorante|toalla sanitaria|crema|perfume|hilo dental|cepillo/i },
];

type MenuCategory = { key: string; menuLabel: string; categorySlugs: string[]; subcategories: Category[] };

export function HeaderMenu() {
  const router = useRouter();
  const brand = useBrand();
  const { catalog } = useStore();
  const [open, setOpen] = useState(false);
  const [expandedCategory, setExpandedCategory] = useState('');
  const [selectedCategory, setSelectedCategory] = useState('');
  const [selectedSubcategory, setSelectedSubcategory] = useState('');
  const [filtersOpen, setFiltersOpen] = useState(false);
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
    return [...preferred, ...remaining];
  }, [categories, roots]);

  const scopedSlugs = useMemo(() => {
    const slugs = selectedSubcategory ? [selectedSubcategory] : selectedCategory.split(',').filter(Boolean);
    return slugs.length ? new Set(slugs.flatMap(slug => [...categorySlugs(categories, slug)])) : null;
  }, [categories, selectedCategory, selectedSubcategory]);
  const brands = useMemo(() => [...new Set((catalog?.products || [])
    .filter(product => !scopedSlugs || Boolean(product.category_ref && scopedSlugs.has(product.category_ref)))
    .map(product => product.brand_ref?.trim())
    .filter((value): value is string => Boolean(value)))].sort((a, b) => a.localeCompare(b, 'es')), [catalog?.products, scopedSlugs]);

  const close = () => setOpen(false);
  const navigate = (path: string) => { close(); router.push(path); };
  const toggleCategory = (category: MenuCategory) => {
    if (Platform.OS !== 'web') UIManager.setLayoutAnimationEnabledExperimental?.(true);
    LayoutAnimation.configureNext(LayoutAnimation.Presets.easeInEaseOut);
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
    setOpen(false);
    router.push(`/catalog${params.size ? `?${params.toString()}` : ''}`);
  };

  return <>
    <Pressable style={styles.trigger} onPress={() => setOpen(true)} accessibilityRole="button" accessibilityLabel="Abrir menú">
      <Ionicons name="menu" size={24} color={colors.ink} />
    </Pressable>
    <Modal visible={open} transparent animationType="fade" onRequestClose={close}>
      <View style={styles.backdrop}>
        <Pressable style={StyleSheet.absoluteFill} onPress={close} accessibilityLabel="Cerrar menú" />
        <View style={styles.drawer}>
          <View style={styles.heading}>
            <View style={styles.logo}><StoreWordmark name={catalog?.store.name || 'Tu Mandaito'} /></View>
            <Pressable style={[styles.close, { backgroundColor: brand.primarySoft }]} onPress={close} accessibilityRole="button" accessibilityLabel="Cerrar menú">
              <Ionicons name="close" size={22} color={brand.primaryDark} />
            </Pressable>
          </View>
          <ScrollView style={styles.scroll} contentContainerStyle={styles.content} showsVerticalScrollIndicator={false} keyboardShouldPersistTaps="handled">
            <Text style={[styles.sectionTitle, { color: brand.primaryDark }]}>Accesos directos</Text>
            <View style={styles.shortcuts}>
              <Shortcut label="Inicio" icon="home-outline" onPress={() => navigate('/')} />
              <Shortcut label="Ofertas" icon="pricetag-outline" onPress={() => navigate('/offers')} />
              <Shortcut label="Mi cuenta" icon="person-outline" onPress={() => navigate('/account')} />
            </View>

            <Text style={[styles.sectionTitle, styles.categoryHeading, { color: brand.primaryDark }]}>Categorías</Text>
            {menuCategories.length ? menuCategories.map(category => {
              const expanded = expandedCategory === category.key;
              const canExpand = category.subcategories.length > 0;
              const selected = selectedCategory === category.categorySlugs.join(',');
              return <View key={category.key} style={styles.categoryGroup}>
                <Pressable style={[styles.categoryRow, selected && styles.categorySelected, selected && { backgroundColor: brand.primarySoft }]} onPress={() => toggleCategory(category)} accessibilityRole="button" accessibilityState={canExpand ? { expanded } : { selected }}>
                  <Text style={[styles.categoryText, selected && { color: brand.primaryDark }]}>{category.menuLabel}</Text>
                  {canExpand ? <Ionicons name={expanded ? 'chevron-up' : 'chevron-down'} size={18} color={brand.primaryDark} /> : null}
                </Pressable>
                {expanded && canExpand ? <View style={styles.subcategoryList}>
                  <Pressable style={[styles.subcategory, !selectedSubcategory && styles.subcategorySelected, !selectedSubcategory && { backgroundColor: brand.primarySoft }]} onPress={() => setSelectedSubcategory('')} accessibilityRole="button" accessibilityState={{ selected: !selectedSubcategory }}>
                    <Text style={[styles.subcategoryText, !selectedSubcategory && { color: brand.primaryDark }]}>Todos los productos</Text>
                  </Pressable>
                  {category.subcategories.map(subcategory => <Pressable key={subcategory.slug} style={[styles.subcategory, selectedSubcategory === subcategory.slug && styles.subcategorySelected, selectedSubcategory === subcategory.slug && { backgroundColor: brand.primarySoft }]} onPress={() => setSelectedSubcategory(subcategory.slug)} accessibilityRole="button" accessibilityState={{ selected: selectedSubcategory === subcategory.slug }}>
                    <Text style={[styles.subcategoryText, selectedSubcategory === subcategory.slug && { color: brand.primaryDark }]}>{subcategory.name}</Text>
                  </Pressable>)}
                </View> : null}
              </View>;
            }) : <Text style={styles.empty}>Las categorías estarán disponibles cuando cargue el catálogo.</Text>}

            <View style={styles.filterHeadingRow}>
              <Text style={[styles.sectionTitle, { color: brand.primaryDark }]}>Filtrar productos</Text>
              <Pressable onPress={() => { LayoutAnimation.configureNext(LayoutAnimation.Presets.easeInEaseOut); setFiltersOpen(value => !value); }} accessibilityRole="button" accessibilityState={{ expanded: filtersOpen }} accessibilityLabel={filtersOpen ? 'Ocultar filtros' : 'Mostrar filtros'}>
                <Ionicons name={filtersOpen ? 'chevron-up' : 'chevron-down'} size={19} color={brand.primaryDark} />
              </Pressable>
            </View>
            {filtersOpen ? <View style={styles.filters}>
              {!selectedCategory ? <Text style={styles.helper}>Filtros generales. Elige una categoría para limitar marcas.</Text> : null}
              <Text style={styles.filterLabel}>Rango de precio</Text>
              <View style={styles.priceRow}>
                <TextInput value={minPrice} onChangeText={value => setMinPrice(value.replace(/[^0-9.,]/g, '').replace(',', '.'))} keyboardType="decimal-pad" placeholder="Mínimo" placeholderTextColor={colors.muted} style={styles.priceInput} accessibilityLabel="Precio mínimo" />
                <Text style={styles.priceSeparator}>a</Text>
                <TextInput value={maxPrice} onChangeText={value => setMaxPrice(value.replace(/[^0-9.,]/g, '').replace(',', '.'))} keyboardType="decimal-pad" placeholder="Máximo" placeholderTextColor={colors.muted} style={styles.priceInput} accessibilityLabel="Precio máximo" />
              </View>
              <Toggle label="Solo ofertas" value={offersOnly} onPress={() => setOffersOnly(value => !value)} />
              <Toggle label="Solo disponibles" value={availableOnly} onPress={() => setAvailableOnly(value => !value)} />
              {brands.length ? <>
                <Text style={styles.filterLabel}>Marca</Text>
                <View style={styles.brandList}>
                  <Pressable style={[styles.brandChip, !selectedBrand && styles.brandChipActive, !selectedBrand && { borderColor: brand.primary, backgroundColor: brand.primarySoft }]} onPress={() => setSelectedBrand('')} accessibilityRole="button" accessibilityState={{ selected: !selectedBrand }}><Text style={[styles.brandText, !selectedBrand && styles.brandTextActive, !selectedBrand && { color: brand.primaryDark }]}>Todas</Text></Pressable>
                  {brands.map(value => <Pressable key={value} style={[styles.brandChip, selectedBrand === value && styles.brandChipActive, selectedBrand === value && { borderColor: brand.primary, backgroundColor: brand.primarySoft }]} onPress={() => setSelectedBrand(value)} accessibilityRole="button" accessibilityState={{ selected: selectedBrand === value }}><Text style={[styles.brandText, selectedBrand === value && styles.brandTextActive, selectedBrand === value && { color: brand.primaryDark }]}>{value}</Text></Pressable>)}
                </View>
              </> : <Text style={styles.helper}>No hay marcas para los productos de esta selección.</Text>}
            </View> : null}
          </ScrollView>
          <View style={styles.footer}>
            <Pressable style={[styles.apply, { backgroundColor: brand.primary }]} onPress={apply} accessibilityRole="button" accessibilityLabel="Ver productos">
              <Text style={[styles.applyText, { color: brand.onPrimary }]}>Ver productos</Text>
              <Ionicons name="arrow-forward" size={18} color={brand.onPrimary} />
            </Pressable>
          </View>
        </View>
      </View>
    </Modal>
  </>;
}

function Shortcut({ label, icon, onPress }: { label: string; icon: React.ComponentProps<typeof Ionicons>['name']; onPress: () => void }) {
  const brand = useBrand();
  return <Pressable style={[styles.shortcut, { backgroundColor: brand.primarySoft }]} onPress={onPress} accessibilityRole="button"><Ionicons name={icon} size={19} color={brand.primaryDark} /><Text style={[styles.shortcutText, { color: brand.primaryDark }]}>{label}</Text></Pressable>;
}

function Toggle({ label, value, onPress }: { label: string; value: boolean; onPress: () => void }) {
  const brand = useBrand();
  return <Pressable style={styles.toggle} onPress={onPress} accessibilityRole="checkbox" accessibilityState={{ checked: value }}><Ionicons name={value ? 'checkbox' : 'square-outline'} size={21} color={brand.primaryDark} /><Text style={styles.toggleText}>{label}</Text></Pressable>;
}

const styles = StyleSheet.create({
  trigger: { width: 40, height: 40, alignItems: 'center', justifyContent: 'center', borderRadius: 13 },
  backdrop: { flex: 1, flexDirection: 'row', backgroundColor: '#10201866' },
  drawer: { width: '88%', maxWidth: 390, height: '100%', paddingTop: 12, backgroundColor: '#fff', shadowColor: '#061b0e', shadowOpacity: .2, shadowRadius: 20, shadowOffset: { width: 8, height: 0 }, elevation: 16 },
  heading: { minHeight: 62, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 18, borderBottomWidth: 1, borderBottomColor: '#edf1ed' },
  logo: { minWidth: 175, alignItems: 'flex-start' },
  close: { width: 42, height: 42, alignItems: 'center', justifyContent: 'center', borderRadius: 21, backgroundColor: colors.primarySoft },
  scroll: { flex: 1 }, content: { paddingHorizontal: 18, paddingTop: 20, paddingBottom: 22 },
  sectionTitle: { color: colors.primaryDark, fontSize: 16, fontWeight: '900' },
  shortcuts: { flexDirection: 'row', gap: 10, marginTop: 12 },
  shortcut: { flex: 1, minHeight: 54, flexDirection: 'row', alignItems: 'center', gap: 10, paddingHorizontal: 13, borderRadius: 14, backgroundColor: colors.primarySoft },
  shortcutText: { color: colors.primaryDark, fontSize: 13, fontWeight: '800' },
  categoryHeading: { marginTop: 25, marginBottom: 9 },
  categoryGroup: { borderBottomWidth: 1, borderBottomColor: '#edf1ed' },
  categoryRow: { minHeight: 52, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 11, borderRadius: 12 },
  categorySelected: { backgroundColor: colors.primarySoft },
  categoryText: { color: '#1d2921', fontSize: 14, fontWeight: '700' },
  subcategoryList: { paddingLeft: 14, paddingBottom: 8 },
  subcategory: { minHeight: 40, justifyContent: 'center', paddingHorizontal: 12, borderRadius: 10 },
  subcategorySelected: { backgroundColor: colors.primarySoft },
  subcategoryText: { color: '#56645a', fontSize: 13, fontWeight: '600' },
  filterHeadingRow: { marginTop: 22, minHeight: 48, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 2 },
  filters: { gap: 13, paddingTop: 3, paddingBottom: 6 },
  helper: { color: '#6b776e', fontSize: 12, lineHeight: 18 },
  filterLabel: { marginTop: 2, color: '#1d2921', fontSize: 13, fontWeight: '800' },
  priceRow: { flexDirection: 'row', alignItems: 'center', gap: 9 },
  priceInput: { flex: 1, height: 44, paddingHorizontal: 12, borderWidth: 1, borderColor: '#dfe6dd', borderRadius: 12, color: '#1d2921', backgroundColor: '#fff' },
  priceSeparator: { color: '#778078', fontSize: 12, fontWeight: '600' },
  toggle: { minHeight: 42, flexDirection: 'row', alignItems: 'center', gap: 9 },
  toggleText: { color: '#253129', fontSize: 13, fontWeight: '600' },
  brandList: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  brandChip: { minHeight: 34, justifyContent: 'center', paddingHorizontal: 12, borderWidth: 1, borderColor: '#dfe6dd', borderRadius: radii.pill, backgroundColor: '#fff' },
  brandChipActive: { borderColor: colors.primary, backgroundColor: colors.primarySoft },
  brandText: { color: '#526057', fontSize: 11, fontWeight: '700' },
  brandTextActive: { color: colors.primaryDark },
  empty: { marginTop: 10, color: '#6b776e', fontSize: 13, lineHeight: 19 },
  footer: { paddingHorizontal: 18, paddingTop: 12, paddingBottom: 18, borderTopWidth: 1, borderTopColor: '#edf1ed', backgroundColor: '#fff' },
  apply: { minHeight: 52, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 9, borderRadius: 15 },
  applyText: { fontSize: 15, fontWeight: '900' },
});
