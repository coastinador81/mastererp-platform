import Ionicons from '@expo/vector-icons/Ionicons';
import { useCanDismiss, useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useMemo, useRef, useState, type ComponentRef } from 'react';
import { ActivityIndicator, Image, Platform, Pressable, ScrollView, Share, StyleSheet, Text, View, useWindowDimensions, type ViewStyle } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useStore } from '@/store/StoreProvider';
import { activePresentations, hasBasePresentation, presentationLabel } from '@/standalone-presentations';
import { cartLinePrice, saleAvailability, saleUnitLabel, variantImageUrl } from '@/types';
import { colors, radii, spacing } from '@/theme';
import { useBrand } from '@/brand';
import { formatStoreMoney, storeCurrency } from '@/money';
import { ProductImage } from '@/components/ProductImage';
import { ProductModel } from '@/components/ProductModel';
import { useCartFeedback } from '@/components/CartFeedback';
import { storefrontScope } from '@/config';
import { blurFocusedElement } from '@/product-navigation';

const brandGreen = '#1C7021';
const lime = '#ACC70D';
const favoritesKey = () => `mastererp.storefront.favorites:${storefrontScope()}`;
const readFavoriteIds = () => {
  if (typeof localStorage === 'undefined') return [] as string[];
  try {
    const value: unknown = JSON.parse(localStorage.getItem(favoritesKey()) || '[]');
    return Array.isArray(value) ? value.filter((id): id is string => typeof id === 'string') : [];
  } catch { return []; }
};

export default function ProductPage() {
  const { id, presentation } = useLocalSearchParams<{ id: string; presentation?: string }>();
  const router = useRouter();
  const canDismiss = useCanDismiss();
  const feedback = useCartFeedback();
  const brand = useBrand();
  const { width, height } = useWindowDimensions();
  const { catalog, add } = useStore();
  const [quantity, setQuantity] = useState(1);
  const [activeImage, setActiveImage] = useState(0);
  const [favoriteState, setFavoriteState] = useState(() => ({ id: String(id), value: readFavoriteIds().includes(String(id)) }));
  const [adding, setAdding] = useState(false);
  const addingRef = useRef(false);
  const productImageRef = useRef<ComponentRef<typeof View>>(null);
  const closeButtonRef = useRef<ComponentRef<typeof Pressable>>(null);
  useEffect(() => {
    if (Platform.OS !== 'web') return;
    const frame = requestAnimationFrame(() => {
      (closeButtonRef.current as unknown as { focus?: () => void } | null)?.focus?.();
    });
    return () => cancelAnimationFrame(frame);
  }, []);
  const close = () => canDismiss ? router.dismiss() : router.replace('/');
  const product = catalog?.products.find(item => item.id === id);
  const money = (value: number) => formatStoreMoney(value, storeCurrency(catalog));

  const isFavorite = product
    ? favoriteState.id === product.id ? favoriteState.value : readFavoriteIds().includes(product.id)
    : false;

  const variants = useMemo(() => product ? activePresentations(product) : [], [product]);
  const selectedVariant = presentation
    ? variants.find(variant => variant.key === presentation)
    : product && hasBasePresentation(product) ? undefined : variants[0];
  const unit = selectedVariant ?? product?.attributes?._catalog?.original_presentation;
  const images = useMemo(() => {
    if (!product) return [];
    return [...new Set([
      variantImageUrl({ product, variant: selectedVariant }),
      product.image_url,
      ...variants.map(variant => variantImageUrl({ product, variant })),
    ].filter((url): url is string => Boolean(url)))];
  }, [product, selectedVariant, variants]);
  const categoryRef = product?.category_ref;
  const category = categoryRef ? catalog?.categories.find(item => item.slug === categoryRef) : undefined;
  const categoryProducts = categoryRef
    ? catalog?.products.filter(item => item.category_ref === categoryRef) ?? []
    : [];
  const panelWidth = Math.min(360, Math.max(260, Math.min(width - 40, width * 0.76))) + 15;
  const panelHeight = Math.min(height * 0.72, Math.max(240, height - 220));
  // Keep more clearance for the fixed footer and position the sheet slightly lower.
  const panelStyle: ViewStyle = {
    width: panelWidth,
    height: panelHeight,
    maxHeight: panelHeight,
    transform: [{ translateY: 18 }],
  };
  const imageWidth = Math.max(0, panelWidth - 32);

  if (!product) return <SafeAreaView style={styles.overlay}>
    <View style={[styles.sheet, panelStyle]} accessibilityViewIsModal>
      <View style={styles.topBar}><View /><Pressable ref={closeButtonRef} onPress={close} style={styles.iconButton} accessibilityRole="button" accessibilityLabel="Cerrar detalle"><Ionicons name="close" size={22} color={brandGreen} /></Pressable></View>
      <View style={styles.empty}><Text style={styles.emptyTitle}>Producto no disponible</Text><Text style={styles.emptyText}>No encontramos este producto en el catálogo actual.</Text><Pressable onPress={close}><Text style={styles.backLink}>Volver a la tienda</Text></Pressable></View>
    </View>
  </SafeAreaView>;

  const maxQuantity = saleAvailability(product, selectedVariant);
  const available = Boolean((selectedVariant || (!presentation && hasBasePresentation(product))) && maxQuantity > 0);
  const orderQuantity = Math.min(quantity, Math.max(1, maxQuantity));
  const finalPrice = cartLinePrice({ product, variant: selectedVariant });
  const presentationText = presentationLabel(product, selectedVariant);
  const shareMessage = [product.name, presentationText !== product.name ? presentationText : undefined, money(finalPrice)].filter(Boolean).join(' · ');
  const onOffer = !selectedVariant && finalPrice < product.price;
  const suggestedProducts = categoryProducts.map(item => {
    const variant = hasBasePresentation(item) ? undefined : activePresentations(item)[0];
    return {
      product: item,
      variant,
      presentation: presentationLabel(item, variant),
      image: variantImageUrl({ product: item, variant }),
      price: cartLinePrice({ product: item, variant }),
      inStock: saleAvailability(item, variant) > 0,
    };
  });
  const toggleFavorite = () => {
    const ids = readFavoriteIds();
    const nextFavorite = !ids.includes(product.id);
    const nextIds = nextFavorite ? [...ids, product.id] : ids.filter(itemId => itemId !== product.id);
    try { if (typeof localStorage !== 'undefined') localStorage.setItem(favoritesKey(), JSON.stringify(nextIds)); } catch { /* Keep the favorite active for this screen when storage is unavailable. */ }
    setFavoriteState({ id: product.id, value: nextFavorite });
    feedback.showToast(nextFavorite ? 'Agregado a favoritos' : 'Quitado de favoritos');
  };
  const addProductToCart = () => {
    if (!available || addingRef.current) return;
    addingRef.current = true;
    setAdding(true);
    try { add(product, orderQuantity, selectedVariant); }
    catch {
      addingRef.current = false;
      setAdding(false);
      feedback.showToast('No se pudo agregar el producto. Inténtalo de nuevo.', 'error');
      return;
    }
    feedback.showToast('Agregado al carrito');
    let navigated = false;
    let navigationTimer: ReturnType<typeof setTimeout> | undefined;
    const returnToStore = () => {
      if (navigated) return;
      navigated = true;
      if (navigationTimer) clearTimeout(navigationTimer);
      close();
    };
    navigationTimer = setTimeout(returnToStore, 900);
    const startFlight = (x: number, y: number, imageWidth: number, imageHeight: number) => {
      const started = feedback.animateToCart({ x, y, width: imageWidth, height: imageHeight }, images[activeImage] || images[0], returnToStore);
      if (!started) returnToStore();
    };
    if (productImageRef.current) productImageRef.current.measureInWindow(startFlight);
    else returnToStore();
  };

  return <SafeAreaView style={styles.overlay}>
    <View style={[styles.sheet, panelStyle]} accessibilityViewIsModal>
      <View style={styles.topBar}>
        <Text style={styles.topLabel}>Detalle del producto</Text>
        <View style={styles.topActions}>
          <Pressable onPress={() => void Share.share({ title: product.name, message: shareMessage })} style={styles.iconButton} accessibilityRole="button" accessibilityLabel="Compartir producto"><Ionicons name="share-social-outline" size={20} color={brandGreen} /></Pressable>
          <Pressable ref={closeButtonRef} onPress={close} style={styles.iconButton} accessibilityRole="button" accessibilityLabel="Cerrar detalle"><Ionicons name="close" size={22} color={brandGreen} /></Pressable>
        </View>
      </View>

      <ScrollView style={styles.scroll} contentContainerStyle={styles.scrollContent} showsVerticalScrollIndicator={false}>
        <View ref={productImageRef} style={styles.gallery}>
          <ScrollView horizontal pagingEnabled nestedScrollEnabled showsHorizontalScrollIndicator={false} onMomentumScrollEnd={event => setActiveImage(Math.round(event.nativeEvent.contentOffset.x / imageWidth))}>
            {(images.length ? images : [undefined]).map((uri, index) => <View key={uri || `fallback-${index}`} style={[styles.gallerySlide, { width: imageWidth }]}>
              <ProductModel uri={index === 0 ? product.attributes?._catalog?.model_url : undefined} name={product.name}
                fallback={<ProductImage uri={uri} style={styles.productImage} iconSize={74} />} />
            </View>)}
          </ScrollView>
          {images.length > 1 ? <View style={styles.imageDots} accessibilityLabel={`Imagen ${activeImage + 1} de ${images.length}`}>
            {images.map((uri, index) => <View key={`${uri}-${index}`} style={[styles.imageDot, index === activeImage && styles.imageDotActive]} />)}
          </View> : null}
          <Pressable style={styles.favoriteButton} onPress={toggleFavorite} accessibilityRole="button" accessibilityLabel={isFavorite ? 'Quitar de favoritos' : 'Añadir a favoritos'} accessibilityState={{ selected: isFavorite }}>
            <Ionicons name={isFavorite ? 'heart' : 'heart-outline'} size={20} color={isFavorite ? brand.primaryDark : brandGreen} />
          </Pressable>
        </View>

        <View style={styles.productInfo}>
          <View style={styles.availabilityRow}>
            <View style={[styles.availabilityDot, { backgroundColor: available ? brandGreen : colors.muted }]} />
            <Text style={[styles.availability, { color: available ? brandGreen : colors.muted }]}>{available ? 'Disponible' : 'No disponible por ahora'}</Text>
          </View>
          {product.brand_ref ? <Text style={styles.brand}>{product.brand_ref}</Text> : null}
          <Text style={styles.title}>{product.name}</Text>
          {presentationText && presentationText !== product.name ? <Text style={styles.presentation}>{presentationText}</Text> : null}
          <View style={styles.priceRow}>
            <Text style={styles.price}>{money(finalPrice)}{saleUnitLabel(unit)}</Text>
            {onOffer ? <Text style={styles.originalPrice}>{money(product.price)}</Text> : null}
          </View>

          <View style={styles.divider} />
          <Text style={styles.sectionTitle}>Detalles del producto</Text>
          <Text style={styles.description}>{product.description?.trim() || 'Sin detalles adicionales publicados.'}</Text>
        </View>

        {suggestedProducts.length ? <View style={styles.categoryBanner}>
          {category?.image_url ? <Image source={{ uri: category.image_url }} style={styles.categoryImage} resizeMode="cover" accessibilityLabel={category.name} /> : null}
          <Text style={[styles.sectionTitle, styles.suggestedHeading]} accessibilityRole="header">Productos sugeridos</Text>
          <View style={styles.suggestedGrid}>
            {suggestedProducts.map(({ product: item, variant, presentation, image, price, inStock }) => <Pressable key={item.id} style={styles.suggestedCard} onPress={() => { blurFocusedElement(); router.push({ pathname: '/product/[id]', params: { id: item.id, ...(variant ? { presentation: variant.key } : {}) } }); }} accessibilityRole="button" accessibilityLabel={`Ver ${item.name}, ${money(price)}${inStock ? '' : ', agotado'}`}>
              <ProductImage uri={image} style={styles.suggestedImage} resizeMode="contain" iconSize={30} />
              <Text style={styles.suggestedName}>{item.name}</Text>
              {presentation && presentation !== item.name ? <Text style={styles.suggestedAvailability}>{presentation}</Text> : null}
              <Text style={styles.suggestedPrice}>{money(price)}</Text>
              {!inStock ? <Text style={styles.suggestedAvailability}>Agotado</Text> : null}
            </Pressable>)}
          </View>
        </View> : null}
      </ScrollView>

      <View style={styles.footer}>
        <View style={styles.footerQuantity}>
          <Text style={styles.quantityLabel}>Cantidad</Text>
          <View style={styles.stepper}>
            <Pressable style={styles.stepButton} disabled={!available || orderQuantity <= 1} onPress={() => setQuantity(value => Math.max(1, value - 1))} accessibilityRole="button" accessibilityLabel="Disminuir cantidad"><Ionicons name="remove" size={18} color={!available || orderQuantity <= 1 ? colors.muted : brandGreen} /></Pressable>
            <Text style={styles.quantity}>{orderQuantity}</Text>
            <Pressable style={styles.stepButton} disabled={!available || orderQuantity >= maxQuantity} onPress={() => setQuantity(value => Math.min(maxQuantity, value + 1))} accessibilityRole="button" accessibilityLabel="Aumentar cantidad"><Ionicons name="add" size={18} color={!available || orderQuantity >= maxQuantity ? colors.muted : brandGreen} /></Pressable>
          </View>
        </View>
        <Pressable style={[styles.addButton, { backgroundColor: brand.primary }, (!available || adding) && styles.disabled]} disabled={!available || adding} onPress={addProductToCart} accessibilityRole="button" accessibilityLabel={available ? `Agregar ${orderQuantity} al carrito` : 'Producto agotado'} accessibilityState={{ disabled: !available || adding, busy: adding }}>
          {adding ? <ActivityIndicator size="small" color="#fff" /> : <Ionicons name="bag-add-outline" size={19} color="#fff" />}
          <Text style={styles.addText}>{!available ? 'Producto agotado' : adding ? 'Agregando…' : 'Agregar al carrito'}</Text>
        </Pressable>
      </View>
    </View>
  </SafeAreaView>;
}

const styles = StyleSheet.create({
  overlay: { flex: 1, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 10, paddingVertical: 10, backgroundColor: '#11221838' },
  sheet: { flex: 0, overflow: 'hidden', alignSelf: 'center', borderRadius: 26, backgroundColor: '#fff', shadowColor: '#12251a', shadowOpacity: 0.18, shadowRadius: 24, shadowOffset: { width: 0, height: 10 }, elevation: 16 },
  topBar: { minHeight: 52, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 14, borderBottomWidth: 1, borderBottomColor: '#eef1ec' },
  topLabel: { color: brandGreen, fontSize: 13, fontWeight: '900' },
  topActions: { flexDirection: 'row', alignItems: 'center', gap: 4 },
  iconButton: { width: 40, height: 40, alignItems: 'center', justifyContent: 'center', borderRadius: 20, backgroundColor: '#f2f7e4' },
  scroll: { flex: 1 },
  scrollContent: { paddingBottom: 18 },
  gallery: { height: 260, marginHorizontal: 16, marginTop: 14, overflow: 'hidden', borderRadius: 20, backgroundColor: '#f5f8ef' },
  gallerySlide: { height: 260, alignItems: 'center', justifyContent: 'center' },
  productImage: { width: '100%', height: '100%' },
  imageDots: { position: 'absolute', bottom: 10, alignSelf: 'center', flexDirection: 'row', gap: 6, paddingHorizontal: 9, paddingVertical: 6, borderRadius: radii.pill, backgroundColor: '#ffffffd9' },
  imageDot: { width: 6, height: 6, borderRadius: 3, backgroundColor: '#cbd5c4' },
  imageDotActive: { width: 16, backgroundColor: lime },
  favoriteButton: { position: 'absolute', top: 10, right: 10, width: 38, height: 38, alignItems: 'center', justifyContent: 'center', borderRadius: 19, borderWidth: 1, borderColor: '#e6edde', backgroundColor: '#ffffffeb', elevation: 2 },
  productInfo: { paddingHorizontal: 18, paddingTop: 18 },
  availabilityRow: { flexDirection: 'row', alignItems: 'center', gap: 7 },
  availabilityDot: { width: 7, height: 7, borderRadius: 4 },
  availability: { fontSize: 11, fontWeight: '800' },
  brand: { marginTop: 12, color: brandGreen, fontSize: 10, fontWeight: '900', letterSpacing: 1, textTransform: 'uppercase' },
  title: { marginTop: 5, color: brandGreen, fontSize: 25, lineHeight: 30, fontWeight: '900', letterSpacing: -0.5 },
  presentation: { marginTop: 4, color: '#606c62', fontSize: 13, fontWeight: '600' },
  priceRow: { marginTop: 12, flexDirection: 'row', alignItems: 'baseline', gap: spacing.sm },
  price: { color: brandGreen, fontSize: 23, fontWeight: '900' },
  originalPrice: { color: colors.muted, fontSize: 12, textDecorationLine: 'line-through' },
  divider: { height: 1, marginTop: 18, backgroundColor: '#edf0eb' },
  sectionTitle: { color: brandGreen, fontSize: 16, fontWeight: '900' },
  description: { marginTop: 7, color: '#58645b', fontSize: 12, lineHeight: 19 },
  categoryBanner: { marginTop: 24, marginHorizontal: 16, overflow: 'hidden', borderRadius: 18, borderWidth: 1, borderColor: '#e6edde', backgroundColor: '#f5f8ef' },
  categoryImage: { width: '100%', aspectRatio: 16 / 9 },
  suggestedHeading: { marginHorizontal: 12, marginTop: 12, marginBottom: 10 },
  suggestedGrid: { flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'space-between', rowGap: 8, paddingHorizontal: 10, paddingBottom: 10 },
  suggestedCard: { width: '48%', overflow: 'hidden', paddingBottom: 8, borderWidth: 1, borderColor: '#e6edde', borderRadius: 12, backgroundColor: '#fff' },
  suggestedImage: { width: '100%', height: 84, backgroundColor: '#f5f8ef' },
  suggestedName: { marginTop: 6, paddingHorizontal: 8, color: '#213126', fontSize: 12, lineHeight: 16, fontWeight: '800' },
  suggestedPrice: { marginTop: 3, paddingHorizontal: 8, color: brandGreen, fontSize: 12, fontWeight: '900' },
  suggestedAvailability: { marginTop: 3, paddingHorizontal: 8, color: colors.muted, fontSize: 11 },
  footer: { gap: 10, paddingHorizontal: 16, paddingTop: 12, paddingBottom: 12, borderTopWidth: 1, borderTopColor: '#e9eee6', backgroundColor: '#fff' },
  footerQuantity: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  quantityLabel: { color: '#354238', fontSize: 12, fontWeight: '800' },
  stepper: { height: 38, flexDirection: 'row', alignItems: 'center', overflow: 'hidden', borderWidth: 1, borderColor: '#dfe7d7', borderRadius: radii.pill },
  stepButton: { width: 42, height: 38, alignItems: 'center', justifyContent: 'center' },
  quantity: { width: 30, color: brandGreen, fontSize: 13, fontWeight: '900', textAlign: 'center' },
  addButton: { minHeight: 48, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, borderRadius: 15 },
  addText: { color: '#fff', fontSize: 13, fontWeight: '900' },
  disabled: { opacity: 0.5 },
  empty: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 24 },
  emptyTitle: { color: brandGreen, fontSize: 20, fontWeight: '900' },
  emptyText: { marginTop: 8, color: '#606c62', fontSize: 12, textAlign: 'center' },
  backLink: { marginTop: spacing.md, color: brandGreen, fontWeight: '900' },
});
