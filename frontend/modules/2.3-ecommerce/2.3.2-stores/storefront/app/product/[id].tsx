import Ionicons from '@expo/vector-icons/Ionicons';
import { useCanDismiss, useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useMemo, useRef, useState, type ComponentRef } from 'react';
import { ActivityIndicator, Animated, Easing, Image, PanResponder, Platform, Pressable, ScrollView, Share, StyleSheet, Text, View, useWindowDimensions, type ViewStyle } from 'react-native';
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
import { storefrontConfig, storefrontScope } from '@/config';

const favoritesKey = () => `mastererp.storefront.favorites:${storefrontScope()}`;
const readFavoriteIds = () => {
  if (typeof localStorage === 'undefined') return [] as string[];
  try {
    const value: unknown = JSON.parse(localStorage.getItem(favoritesKey()) || '[]');
    return Array.isArray(value) ? value.filter((id): id is string => typeof id === 'string') : [];
  } catch { return []; }
};

export default function ProductPage() {
  const { id, presentation, related } = useLocalSearchParams<{ id: string; presentation?: string; related?: string }>();
  const router = useRouter();
  const canDismiss = useCanDismiss();
  const feedback = useCartFeedback();
  const brand = useBrand();
  const { width, height } = useWindowDimensions();
  const { catalog, add } = useStore();
  const [quantity, setQuantity] = useState(1);
  const [descriptionExpanded, setDescriptionExpanded] = useState(false);
  const [activeImage, setActiveImage] = useState(0);
  const [favoriteState, setFavoriteState] = useState(() => ({ id: String(id), value: readFavoriteIds().includes(String(id)) }));
  const [adding, setAdding] = useState(false);
  const [swipeResult, setSwipeResult] = useState<'add' | 'discard' | null>(null);
  const addingRef = useRef(false);
  const seenProductIds = useRef(new Set<string>());
  const productImageRef = useRef<ComponentRef<typeof View>>(null);
  const [swipeX] = useState(() => new Animated.Value(0));
  const [swipeY] = useState(() => new Animated.Value(0));
  useEffect(() => {
    seenProductIds.current.add(String(id));
    setQuantity(1);
    setDescriptionExpanded(false);
    setActiveImage(0);
    setFavoriteState({ id: String(id), value: readFavoriteIds().includes(String(id)) });
    setAdding(false);
    addingRef.current = false;
    setSwipeResult(null);
    swipeX.setValue(0);
    swipeY.setValue(0);
  }, [id, swipeX, swipeY]);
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
  const isSalas = storefrontConfig.domain === 'salascorreia.pt';
  const categoryRef = product?.category_ref;
  const category = categoryRef ? catalog?.categories.find(item => item.slug === categoryRef) : undefined;
  const categoryProducts = categoryRef
    ? catalog?.products.filter(item => item.category_ref === categoryRef) ?? []
    : [];
  const panelWidth = Math.min(360, Math.max(260, Math.min(width - 40, width * 0.76))) + 15;
  // A 5 px shorter centered sheet starts 2.5 px lower before translation.
  const panelStyle: ViewStyle = {
    width: panelWidth,
    maxHeight: Platform.OS === 'web' ? 'calc(94% - 5px)' as ViewStyle['maxHeight'] : '94%',
  };
  const panelOffsetY = Platform.OS === 'web' ? 17.5 : 15;
  const imageWidth = Math.max(0, panelWidth - 32);

  if (!product) return <SafeAreaView style={styles.overlay}>
    <View style={[styles.sheet, panelStyle]}>
      <View style={styles.topBar}><View /><Pressable onPress={close} style={[styles.iconButton, { backgroundColor: brand.primarySoft }]} accessibilityRole="button" accessibilityLabel="Cerrar detalle"><Ionicons name="close" size={22} color={brand.primaryDark} /></Pressable></View>
      <View style={styles.empty}><Text style={[styles.emptyTitle, { color: brand.primaryDark }]}>Producto no disponible</Text><Text style={styles.emptyText}>No encontramos este producto en el catálogo actual.</Text><Pressable onPress={close}><Text style={[styles.backLink, { color: brand.primaryDark }]}>Volver a la tienda</Text></Pressable></View>
    </View>
  </SafeAreaView>;

  const maxQuantity = saleAvailability(product, selectedVariant);
  const available = Boolean((selectedVariant || (!presentation && hasBasePresentation(product))) && maxQuantity > 0);
  const orderQuantity = Math.min(quantity, Math.max(1, maxQuantity));
  const finalPrice = cartLinePrice({ product, variant: selectedVariant });
  const presentationText = presentationLabel(product, selectedVariant);
  const shareMessage = [product.name, presentationText !== product.name ? presentationText : undefined, money(finalPrice)].filter(Boolean).join(' · ');
  const onOffer = !selectedVariant && finalPrice < product.price;
  const suggestedProducts = categoryProducts.filter(item => item.id !== product.id).map(item => {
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
  const openNextRelated = () => {
    const next = suggestedProducts.find(item => item.inStock && !seenProductIds.current.has(item.product.id));
    if (!next) return false;
    seenProductIds.current.add(next.product.id);
    router.replace({ pathname: '/product/[id]', params: { id: next.product.id, ...(next.variant ? { presentation: next.variant.key } : {}), related: '1' } });
    return true;
  };
  const toggleFavorite = () => {
    const ids = readFavoriteIds();
    const nextFavorite = !ids.includes(product.id);
    const nextIds = nextFavorite ? [...ids, product.id] : ids.filter(itemId => itemId !== product.id);
    try { if (typeof localStorage !== 'undefined') localStorage.setItem(favoritesKey(), JSON.stringify(nextIds)); } catch { /* Keep the favorite active for this screen when storage is unavailable. */ }
    setFavoriteState({ id: product.id, value: nextFavorite });
    feedback.showToast(nextFavorite ? 'Agregado a favoritos' : 'Quitado de favoritos');
  };
  const addProductToCart = (onFlightStart?: () => void) => {
    if (!available || addingRef.current) return;
    addingRef.current = true;
    setAdding(true);
    try { add(product, orderQuantity, selectedVariant); }
    catch {
      addingRef.current = false;
      setAdding(false);
      feedback.showToast('No se pudo agregar el producto. Inténtalo de nuevo.', 'error');
      Animated.parallel([
        Animated.spring(swipeX, { toValue: 0, useNativeDriver: true }),
        Animated.spring(swipeY, { toValue: 0, useNativeDriver: true }),
      ]).start();
      return;
    }
    feedback.showToast(isSalas ? 'Adicionado ao carrinho' : 'Agregado al carrito');
    let navigated = false;
    let navigationTimer: ReturnType<typeof setTimeout> | undefined;
    const returnToStore = () => {
      if (navigated) return;
      navigated = true;
      if (navigationTimer) clearTimeout(navigationTimer);
      if (!openNextRelated()) close();
    };
    navigationTimer = setTimeout(returnToStore, 900);
    const startFlight = (x: number, y: number, imageWidth: number, imageHeight: number) => {
      const started = feedback.animateToCart({ x, y, width: imageWidth, height: imageHeight }, images[activeImage] || images[0], returnToStore);
      onFlightStart?.();
      if (!started) returnToStore();
    };
    if (productImageRef.current) productImageRef.current.measureInWindow(startFlight);
    else { onFlightStart?.(); returnToStore(); }
  };

  const settleSwipe = (dx: number, velocityX: number) => {
    const threshold = Math.max(90, panelWidth * 0.24);
    const swipeRight = dx > threshold || (dx > 36 && velocityX > 0.75);
    const swipeLeft = dx < -threshold || (dx < -36 && velocityX < -0.75);
    if (swipeRight && available && !addingRef.current) {
      setSwipeResult('add');
      setTimeout(() => setSwipeResult(null), 850);
      // Start the cart flight from the current image position, then toss the card out of view.
      addProductToCart(() => tossCard(1));
      return;
    }
    if (swipeLeft) {
      setSwipeResult('discard');
      setTimeout(() => setSwipeResult(null), 850);
      tossCard(-1, () => setTimeout(() => { if (!openNextRelated()) close(); }, 220));
      return;
    }
    if (swipeRight && !available) feedback.showToast(isSalas ? 'Este produto não está disponível' : 'Este producto no está disponible', 'error');
    Animated.parallel([
      Animated.spring(swipeX, { toValue: 0, useNativeDriver: true }),
      Animated.spring(swipeY, { toValue: 0, useNativeDriver: true }),
    ]).start();
  };
  const tossCard = (direction: -1 | 1, onFinished?: () => void) => Animated.parallel([
    Animated.timing(swipeX, { toValue: direction * (width + panelWidth), duration: 300, easing: Easing.out(Easing.quad), useNativeDriver: true }),
    Animated.timing(swipeY, { toValue: -height * 0.2, duration: 300, easing: Easing.out(Easing.quad), useNativeDriver: true }),
  ]).start(({ finished }) => { if (finished) onFinished?.(); });
  // PanResponder retains these handlers for touch events; it does not read the Animated.Value during render.
  // eslint-disable-next-line react-hooks/refs
  const panResponder = PanResponder.create({
    onMoveShouldSetPanResponder: (_, gesture) => Math.abs(gesture.dx) > 12 && Math.abs(gesture.dx) > Math.abs(gesture.dy) * 1.25,
    onPanResponderMove: (_, gesture) => { swipeX.setValue(gesture.dx); swipeY.setValue(gesture.dy); },
    onPanResponderRelease: (_, gesture) => settleSwipe(gesture.dx, gesture.vx),
    onPanResponderTerminate: () => Animated.parallel([
      Animated.spring(swipeX, { toValue: 0, useNativeDriver: true }),
      Animated.spring(swipeY, { toValue: 0, useNativeDriver: true }),
    ]).start(),
  });
  const rotation = swipeX.interpolate({ inputRange: [-panelWidth, panelWidth], outputRange: ['-13deg', '13deg'], extrapolate: 'clamp' });
  const addHintOpacity = swipeX.interpolate({ inputRange: [0, 70], outputRange: [0, 1], extrapolate: 'clamp' });
  const discardHintOpacity = swipeX.interpolate({ inputRange: [-70, 0], outputRange: [1, 0], extrapolate: 'clamp' });
  const animatedSheetStyle = [styles.sheet, panelStyle, { transform: [{ translateX: swipeX }, { translateY: Animated.add(swipeY, panelOffsetY) }, { rotate: rotation }] }];
  const swipeHints = <View pointerEvents="none" style={styles.swipeHints}>
    <Animated.View style={[styles.swipeHint, styles.addHint, { opacity: addHintOpacity }]}><Text style={[styles.swipeHintText, { color: brand.primaryDark }]}>{isSalas ? 'ADICIONAR' : 'AL CARRITO'}</Text></Animated.View>
    <Animated.View style={[styles.swipeHint, styles.discardHint, { opacity: discardHintOpacity }]}><Ionicons name="close" size={20} color={colors.danger} /><Text style={[styles.swipeHintText, { color: colors.danger }]}>DESCARTAR</Text></Animated.View>
  </View>;
  const swipeDecision = swipeResult ? <View pointerEvents="none" style={styles.swipeDecisionOverlay}>
    <View style={[styles.swipeDecisionBadge, swipeResult === 'add' ? styles.swipeDecisionAdd : styles.swipeDecisionDiscard]}>
      <Ionicons name={swipeResult === 'add' ? 'checkmark-circle' : 'close-circle'} size={34} color={swipeResult === 'add' ? colors.success : '#D62828'} />
      <Text style={[styles.swipeDecisionText, { color: swipeResult === 'add' ? colors.success : '#D62828' }]}>{swipeResult === 'add' ? (isSalas ? 'ADICIONADO' : 'AL CARRITO') : 'DESCARTADO'}</Text>
    </View>
  </View> : null;

  const recommendations = suggestedProducts.length ? <View style={[styles.categoryBanner, { backgroundColor: brand.primarySoft }]}>
          {!isSalas && category?.image_url ? <Image source={{ uri: category.image_url }} style={styles.categoryImage} resizeMode="cover" accessibilityLabel={category.name} /> : null}
          <Text style={[styles.sectionTitle, styles.suggestedHeading, { color: brand.primaryDark }]} accessibilityRole="header">{isSalas ? 'Produtos sugeridos' : 'Productos sugeridos'}</Text>
          <View style={styles.suggestedGrid}>
            {suggestedProducts.map(({ product: item, variant, presentation, image, price, inStock }) => <Pressable key={item.id} style={styles.suggestedCard} onPress={() => router.push({ pathname: '/product/[id]', params: { id: item.id, ...(variant ? { presentation: variant.key } : {}) } })} accessibilityRole="button" accessibilityLabel={`Ver ${item.name}, ${money(price)}${inStock ? '' : (isSalas ? ', esgotado' : ', agotado')}`}>
              <ProductImage uri={image} style={[styles.suggestedImage, { backgroundColor: brand.primarySoft }]} resizeMode="contain" iconSize={30} />
              <Text style={styles.suggestedName}>{item.name}</Text>
              {presentation && presentation !== item.name ? <Text style={styles.suggestedAvailability}>{presentation}</Text> : null}
              <Text style={[styles.suggestedPrice, { color: brand.primaryDark }]}>{money(price)}</Text>
              {!inStock ? <Text style={styles.suggestedAvailability}>{isSalas ? 'Esgotado' : 'Agotado'}</Text> : null}
            </Pressable>)}
          </View>
        </View> : null;

  if (isSalas) return <SafeAreaView style={styles.overlay}>
    <Animated.View {...panResponder.panHandlers} style={animatedSheetStyle}>
    {swipeHints}
    <View style={salasStyles.header}>
      <Pressable style={[salasStyles.headerButton, { backgroundColor: brand.primary }]} onPress={close}
        accessibilityRole="button" accessibilityLabel="Voltar">
        <Ionicons name="arrow-back" size={18} color={brand.onPrimary} />
      </Pressable>
      <Text style={salasStyles.headerTitle} numberOfLines={1}>{category?.name || product.name}</Text>
      <Pressable style={[salasStyles.headerButton, { backgroundColor: brand.primary }]} onPress={() => router.push('/cart')}
        accessibilityRole="button" accessibilityLabel="Ver carrinho">
        <Ionicons name="cart-outline" size={18} color={brand.onPrimary} />
      </Pressable>
    </View>
    <ScrollView style={styles.scroll} contentContainerStyle={salasStyles.content}>
      <View ref={productImageRef} style={[salasStyles.cover, { backgroundColor: brand.primarySoft }]}>
        <ProductImage uri={images[activeImage] || images[0]} style={salasStyles.photo} resizeMode="contain" iconSize={54} />
      </View>
      {images.length > 1 && <ScrollView horizontal showsHorizontalScrollIndicator={false}
        contentContainerStyle={salasStyles.thumbnails}>
        {images.map((uri, index) => <Pressable key={uri}
          style={[salasStyles.thumbnail, { borderColor: index === activeImage ? brand.primary : colors.line }]}
          accessibilityRole="button" accessibilityState={{ selected: index === activeImage }}
          accessibilityLabel={`Ver fotografia ${index + 1}`} onPress={() => setActiveImage(index)}>
          <ProductImage uri={uri} style={salasStyles.photo} resizeMode="cover" />
        </Pressable>)}
      </ScrollView>}
      <View style={salasStyles.details}>
        <View style={salasStyles.identity}>
          <Text style={salasStyles.productName}>{product.name}</Text>
          {product.brand_ref && <Text style={salasStyles.muted}>{product.brand_ref}</Text>}
          {presentationText && presentationText !== product.name && <Text style={salasStyles.muted}>{presentationText}</Text>}
        </View>
        <View style={salasStyles.price}>
          <Text style={[salasStyles.priceText, { color: onOffer ? colors.offer : brand.primaryDark }]}>{money(finalPrice)}{saleUnitLabel(unit)}</Text>
          {onOffer && <Text style={styles.originalPrice}>{money(product.price)}</Text>}
        </View>
      </View>
      <View style={salasStyles.quantity}>
        <Pressable onPress={() => setQuantity(orderQuantity - 1)} disabled={!available || orderQuantity <= 1}
          style={salasStyles.quantityControl} accessibilityRole="button" accessibilityLabel="Diminuir quantidade">
          <Ionicons name="remove-circle-outline" size={23} color={orderQuantity <= 1 || !available ? colors.muted : brand.primaryDark} />
        </Pressable>
        <Text style={[salasStyles.quantityValue, { borderColor: brand.primaryDark }]}>{orderQuantity}</Text>
        <Pressable onPress={() => setQuantity(orderQuantity + 1)} disabled={!available || orderQuantity >= maxQuantity}
          style={salasStyles.quantityControl} accessibilityRole="button" accessibilityLabel="Aumentar quantidade">
          <Ionicons name="add-circle-outline" size={23} color={!available || orderQuantity >= maxQuantity ? colors.muted : brand.primaryDark} />
        </Pressable>
      </View>
      {product.description?.trim() && <View style={salasStyles.description}>
        <Text style={salasStyles.muted} numberOfLines={descriptionExpanded ? undefined : 3}>{product.description.trim()}</Text>
        {product.description.trim().length > 110 && <Pressable
          accessibilityRole="button" accessibilityState={{ expanded: descriptionExpanded }}
          onPress={() => setDescriptionExpanded(value => !value)} style={salasStyles.readMore}>
          <Text style={[salasStyles.readMoreText, { color: brand.primaryDark }]}>{descriptionExpanded ? 'Ler menos' : 'Ler mais'}</Text>
          <Ionicons name={descriptionExpanded ? 'chevron-up' : 'chevron-down'} size={14} color={brand.primaryDark} />
        </Pressable>}
      </View>}
      <Pressable onPress={() => addProductToCart()} disabled={!available || adding}
        style={[salasStyles.pay, { backgroundColor: brand.primary }, (!available || adding) && styles.disabled]}
        accessibilityRole="button" accessibilityState={{ disabled: !available || adding, busy: adding }}>
        <Text style={[salasStyles.payText, { color: brand.onPrimary }]}>{!available ? 'Produto esgotado' : adding ? 'A adicionar…' : 'Adicionar ao carrinho'}</Text>
      </Pressable>
      {recommendations}
    </ScrollView>
    </Animated.View>
    {swipeDecision}
  </SafeAreaView>;
  return <SafeAreaView style={styles.overlay}>
    <Animated.View {...panResponder.panHandlers} style={animatedSheetStyle}>
      <View style={styles.topBar}>
        <Text style={[styles.topLabel, { color: brand.primaryDark }]}>Detalle del producto</Text>
        <View style={styles.topActions}>
          <Pressable onPress={() => void Share.share({ title: product.name, message: shareMessage })} style={[styles.iconButton, { backgroundColor: brand.primarySoft }]} accessibilityRole="button" accessibilityLabel="Compartir producto"><Ionicons name="share-social-outline" size={20} color={brand.primaryDark} /></Pressable>
          <Pressable onPress={close} style={[styles.iconButton, { backgroundColor: brand.primarySoft }]} accessibilityRole="button" accessibilityLabel="Cerrar detalle"><Ionicons name="close" size={22} color={brand.primaryDark} /></Pressable>
        </View>
      </View>
      {swipeHints}

      <ScrollView style={styles.scroll} contentContainerStyle={styles.scrollContent} showsVerticalScrollIndicator={false}>
        <View ref={productImageRef} style={[styles.gallery, { backgroundColor: brand.primarySoft }]}>
          <ScrollView horizontal pagingEnabled nestedScrollEnabled showsHorizontalScrollIndicator={false} onMomentumScrollEnd={event => setActiveImage(Math.round(event.nativeEvent.contentOffset.x / imageWidth))}>
            {(images.length ? images : [undefined]).map((uri, index) => <View key={uri || `fallback-${index}`} style={[styles.gallerySlide, { width: imageWidth }]}>
              <ProductModel uri={index === 0 ? product.attributes?._catalog?.model_url : undefined} name={product.name}
                fallback={<ProductImage uri={uri} style={styles.productImage} iconSize={74} />} />
            </View>)}
          </ScrollView>
          {images.length > 1 ? <View style={styles.imageDots} accessibilityLabel={`Imagen ${activeImage + 1} de ${images.length}`}>
            {images.map((uri, index) => <View key={`${uri}-${index}`} style={[styles.imageDot, index === activeImage && styles.imageDotActive, index === activeImage && { backgroundColor: brand.secondary }]} />)}
          </View> : null}
          <Pressable style={styles.favoriteButton} onPress={toggleFavorite} accessibilityRole="button" accessibilityLabel={isFavorite ? 'Quitar de favoritos' : 'Añadir a favoritos'} accessibilityState={{ selected: isFavorite }}>
            <Ionicons name={isFavorite ? 'heart' : 'heart-outline'} size={20} color={isFavorite ? brand.primaryDark : brand.primaryDark} />
          </Pressable>
        </View>

        <View style={styles.productInfo}>
          {related === '1' ? <View style={styles.relatedPrompt}>
            <Ionicons name="sparkles" size={16} color="#003B71" />
            <Text style={styles.relatedPromptText}>{isSalas ? 'Também pode gostar deste produto' : 'También te puede interesar para completar tu compra'}</Text>
          </View> : null}
          <View style={styles.availabilityRow}>
            <View style={[styles.availabilityDot, { backgroundColor: available ? brand.primaryDark : colors.muted }]} />
            <Text style={[styles.availability, { color: available ? brand.primaryDark : colors.muted }]}>{available ? (isSalas ? 'Disponível' : 'Disponible') : (isSalas ? 'Indisponível' : 'No disponible por ahora')}</Text>
          </View>
          {product.brand_ref ? <Text style={[styles.brand, { color: brand.primaryDark }]}>{product.brand_ref}</Text> : null}
          <Text style={[styles.title, { color: brand.primaryDark }]}>{product.name}</Text>
          {presentationText && presentationText !== product.name ? <Text style={styles.presentation}>{presentationText}</Text> : null}
          <View style={styles.priceRow}>
            <Text style={[styles.price, { color: onOffer ? colors.offer : brand.primaryDark }]}>{money(finalPrice)}{saleUnitLabel(unit)}</Text>
            {onOffer ? <Text style={styles.originalPrice}>{money(product.price)}</Text> : null}
          </View>

          <View style={styles.divider} />
          <Text style={[styles.sectionTitle, { color: brand.primaryDark }]}>{isSalas ? 'Detalhes do produto' : 'Detalles del producto'}</Text>
          <Text style={styles.description}>{product.description?.trim() || (isSalas ? 'Sem detalhes adicionais.' : 'Sin detalles adicionales publicados.')}</Text>
        </View>

        {recommendations}
      </ScrollView>

      <View style={styles.footer}>
        <View style={styles.footerQuantity}>
          <Text style={styles.quantityLabel}>{isSalas ? 'Quantidade' : 'Cantidad'}</Text>
          <View style={styles.stepper}>
            <Pressable style={styles.stepButton} disabled={!available || orderQuantity <= 1} onPress={() => setQuantity(value => Math.max(1, value - 1))} accessibilityRole="button" accessibilityLabel="Disminuir cantidad"><Ionicons name="remove" size={18} color={!available || orderQuantity <= 1 ? colors.muted : brand.primaryDark} /></Pressable>
            <Text style={[styles.quantity, { color: brand.primaryDark }]}>{orderQuantity}</Text>
            <Pressable style={styles.stepButton} disabled={!available || orderQuantity >= maxQuantity} onPress={() => setQuantity(value => Math.min(maxQuantity, value + 1))} accessibilityRole="button" accessibilityLabel="Aumentar cantidad"><Ionicons name="add" size={18} color={!available || orderQuantity >= maxQuantity ? colors.muted : brand.primaryDark} /></Pressable>
          </View>
        </View>
        <Pressable style={[styles.addButton, { backgroundColor: '#FFC928' }, (!available || adding) && styles.disabled]} disabled={!available || adding} onPress={() => addProductToCart()} accessibilityRole="button" accessibilityLabel={available ? `Agregar ${orderQuantity} al carrito` : 'Producto agotado'} accessibilityState={{ disabled: !available || adding, busy: adding }}>
          {adding ? <ActivityIndicator size="small" color="#003B71" /> : <Ionicons name="bag-add-outline" size={19} color="#003B71" />}
          <Text style={[styles.addText, { color: '#003B71' }]}>{isSalas ? (!available ? 'Produto esgotado' : adding ? 'A adicionar…' : 'Adicionar ao carrinho') : (!available ? 'Producto agotado' : adding ? 'Agregando…' : 'Agregar al carrito')}</Text>
        </Pressable>
      </View>
    </Animated.View>
    {swipeDecision}
  </SafeAreaView>;
}

const styles = StyleSheet.create({
  overlay: { flex: 1, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 10, paddingTop: 10, paddingBottom: 82, backgroundColor: '#20212438' },
  sheet: { flex: 1, overflow: 'hidden', alignSelf: 'center', borderRadius: 26, backgroundColor: '#fff', shadowColor: colors.ink, shadowOpacity: 0.18, shadowRadius: 24, shadowOffset: { width: 0, height: 10 }, elevation: 16, transform: [{ translateY: 15 }] },
  topBar: { minHeight: 52, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 14, borderBottomWidth: 1, borderBottomColor: colors.line },
  topLabel: { fontSize: 13, fontWeight: '900' },
  topActions: { flexDirection: 'row', alignItems: 'center', gap: 4 },
  iconButton: { width: 40, height: 40, alignItems: 'center', justifyContent: 'center', borderRadius: 20 },
  swipeHints: { position: 'absolute', zIndex: 5, top: 72, left: 16, right: 16, flexDirection: 'row', justifyContent: 'space-between' },
  swipeHint: { paddingHorizontal: 10, paddingVertical: 6, borderWidth: 2, borderRadius: 9, backgroundColor: '#ffffffed' },
  addHint: { borderColor: colors.success, transform: [{ rotate: '-8deg' }] },
  discardHint: { borderColor: colors.danger, flexDirection: 'row', alignItems: 'center', gap: 4, transform: [{ rotate: '8deg' }] },
  swipeHintText: { fontSize: 11, fontWeight: '900', letterSpacing: 1 },
  swipeDecisionOverlay: { ...StyleSheet.absoluteFill, zIndex: 20, elevation: 20, alignItems: 'center', justifyContent: 'center' },
  swipeDecisionBadge: { minWidth: 170, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, paddingHorizontal: 18, paddingVertical: 14, borderWidth: 3, borderRadius: 18, backgroundColor: '#ffffffef' },
  swipeDecisionAdd: { borderColor: colors.success },
  swipeDecisionDiscard: { borderColor: '#D62828' },
  swipeDecisionText: { fontSize: 15, fontWeight: '900', letterSpacing: 1 },
  scroll: { flex: 1 },
  scrollContent: { paddingBottom: 18 },
  gallery: { height: 260, marginHorizontal: 16, marginTop: 14, overflow: 'hidden', borderRadius: 20 },
  gallerySlide: { height: 260, alignItems: 'center', justifyContent: 'center' },
  productImage: { width: '100%', height: '100%' },
  imageDots: { position: 'absolute', bottom: 10, alignSelf: 'center', flexDirection: 'row', gap: 6, paddingHorizontal: 9, paddingVertical: 6, borderRadius: radii.pill, backgroundColor: '#ffffffd9' },
  imageDot: { width: 6, height: 6, borderRadius: 3, backgroundColor: colors.line },
  imageDotActive: { width: 16 },
  favoriteButton: { position: 'absolute', top: 10, right: 10, width: 38, height: 38, alignItems: 'center', justifyContent: 'center', borderRadius: 19, borderWidth: 1, borderColor: colors.line, backgroundColor: '#ffffffeb', elevation: 2 },
  productInfo: { paddingHorizontal: 18, paddingTop: 18 },
  relatedPrompt: { minHeight: 36, marginBottom: 12, paddingHorizontal: 11, flexDirection: 'row', alignItems: 'center', gap: 8, borderRadius: 12, backgroundColor: '#FFF7D6' },
  relatedPromptText: { flex: 1, color: '#003B71', fontSize: 11, lineHeight: 15, fontWeight: '800' },
  availabilityRow: { flexDirection: 'row', alignItems: 'center', gap: 7 },
  availabilityDot: { width: 7, height: 7, borderRadius: 4 },
  availability: { fontSize: 11, fontWeight: '800' },
  brand: { marginTop: 12, fontSize: 10, fontWeight: '900', letterSpacing: 1, textTransform: 'uppercase' },
  title: { marginTop: 5, fontSize: 25, lineHeight: 30, fontWeight: '900', letterSpacing: -0.5 },
  presentation: { marginTop: 4, color: colors.text, fontSize: 13, fontWeight: '600' },
  priceRow: { marginTop: 12, flexDirection: 'row', alignItems: 'baseline', gap: spacing.sm },
  price: { fontSize: 23, fontWeight: '900' },
  originalPrice: { color: colors.muted, fontSize: 12, textDecorationLine: 'line-through' },
  divider: { height: 1, marginTop: 18, backgroundColor: colors.line },
  sectionTitle: { fontSize: 16, fontWeight: '900' },
  description: { marginTop: 7, color: colors.text, fontSize: 12, lineHeight: 19 },
  categoryBanner: { marginTop: 24, marginHorizontal: 16, overflow: 'hidden', borderRadius: 18, borderWidth: 1, borderColor: colors.line },
  categoryImage: { width: '100%', aspectRatio: 16 / 9 },
  suggestedHeading: { marginHorizontal: 12, marginTop: 12, marginBottom: 10 },
  suggestedGrid: { flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'space-between', rowGap: 8, paddingHorizontal: 10, paddingBottom: 10 },
  suggestedCard: { width: '48%', overflow: 'hidden', paddingBottom: 8, borderWidth: 1, borderColor: colors.line, borderRadius: 12, backgroundColor: '#fff' },
  suggestedImage: { width: '100%', height: 84 },
  suggestedName: { marginTop: 6, paddingHorizontal: 8, color: colors.text, fontSize: 12, lineHeight: 16, fontWeight: '800' },
  suggestedPrice: { marginTop: 3, paddingHorizontal: 8, fontSize: 12, fontWeight: '900' },
  suggestedAvailability: { marginTop: 3, paddingHorizontal: 8, color: colors.muted, fontSize: 11 },
  footer: { gap: 10, paddingHorizontal: 16, paddingTop: 12, paddingBottom: 12, borderTopWidth: 1, borderTopColor: colors.line, backgroundColor: '#fff' },
  footerQuantity: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  quantityLabel: { color: colors.text, fontSize: 12, fontWeight: '800' },
  stepper: { height: 38, flexDirection: 'row', alignItems: 'center', overflow: 'hidden', borderWidth: 1, borderColor: colors.line, borderRadius: radii.pill },
  stepButton: { width: 42, height: 38, alignItems: 'center', justifyContent: 'center' },
  quantity: { width: 30, fontSize: 13, fontWeight: '900', textAlign: 'center' },
  addButton: { minHeight: 48, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, borderRadius: 15 },
  addText: { fontSize: 13, fontWeight: '900' },
  disabled: { opacity: 0.5 },
  empty: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 24 },
  emptyTitle: { fontSize: 20, fontWeight: '900' },
  emptyText: { marginTop: 8, color: colors.text, fontSize: 12, textAlign: 'center' },
  backLink: { marginTop: spacing.md, fontWeight: '900' },
});

const salasStyles = StyleSheet.create({
  header: { minHeight: 60, paddingHorizontal: 24, flexDirection: 'row', alignItems: 'center', gap: 12 },
  headerButton: { width: 36, height: 36, borderRadius: 18, alignItems: 'center', justifyContent: 'center' },
  headerTitle: { flex: 1, color: colors.ink, fontSize: 16, textAlign: 'center', fontWeight: '600' },
  content: { paddingHorizontal: 24, paddingTop: 10, paddingBottom: 24, gap: 12 },
  cover: { width: '100%', aspectRatio: 1, borderRadius: 14, overflow: 'hidden' },
  photo: { width: '100%', height: '100%' },
  thumbnails: { gap: 8 },
  thumbnail: { width: 84, height: 48, borderWidth: 1, borderRadius: 6, overflow: 'hidden' },
  details: { flexDirection: 'row', alignItems: 'flex-start', justifyContent: 'space-between', gap: 10, marginTop: 8 },
  identity: { flex: 1, gap: 3 },
  productName: { color: colors.ink, fontSize: 19, fontWeight: '700' },
  price: { alignItems: 'flex-end' },
  priceText: { fontSize: 18, fontWeight: '700' },
  muted: { color: colors.text, fontSize: 13, lineHeight: 18 },
  quantity: { flexDirection: 'row', alignItems: 'center', gap: 2 },
  quantityControl: { width: 36, height: 42, alignItems: 'center', justifyContent: 'center' },
  quantityValue: { minWidth: 29, borderWidth: 1, paddingVertical: 3, textAlign: 'center', color: colors.ink },
  description: { paddingTop: 10, borderTopWidth: 1, borderTopColor: colors.line, gap: 8 },
  readMore: { minHeight: 32, alignSelf: 'flex-start', flexDirection: 'row', alignItems: 'center', gap: 5 },
  readMoreText: { fontSize: 13, textDecorationLine: 'underline' },
  pay: { minHeight: 46, borderRadius: 9, alignItems: 'center', justifyContent: 'center' },
  payText: { fontSize: 15, fontWeight: '800' },
});
