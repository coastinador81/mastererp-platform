import { ScrollArrows } from '@/components/ScrollArrows';
import { ProductOverlay } from '@/components/ProductOverlay';
import Ionicons from '@expo/vector-icons/Ionicons';
import { useCanDismiss, useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useMemo, useRef, useState, type ComponentRef, type RefObject } from 'react';
import { ActivityIndicator, Animated, Easing, Image, Platform, Pressable, ScrollView, StyleSheet, Text, View, useWindowDimensions, type ViewStyle } from 'react-native';
import { SafeAreaView, useSafeAreaInsets } from 'react-native-safe-area-context';
import { productAssistantLayout } from '@/product-modal-layout';
import { useStore } from '@/store/StoreProvider';
import { activePresentations, hasBasePresentation, presentationLabel } from '@/standalone-presentations';
import { cartLineKey, cartLinePrice, saleAvailability, saleUnitLabel, variantImageUrl, type Product } from '@/types';
import { colors, spacing } from '@/theme';
import { useBrand } from '@/brand';
import { formatStoreMoney, storeCurrency } from '@/money';
import { SuggestedProductsRail } from '@/components/SuggestedProductsRail';
import { useProductSheetTrail } from '@/components/useProductSheetTrail';
import { SalasProductSheet } from '@/components/SalasProductSheet';
import { FavoriteButton } from '@/components/FavoriteButton';
import { ProductImage } from '@/components/ProductImage';
import { ProductModel } from '@/components/ProductModel';
import { useCartFeedback } from '@/components/CartFeedback';
import { useAssistantControls } from '@/components/Screen';
import { usePanResponder } from '@/components/usePanResponder';
import { storeCopy as t } from '@/storefront-copy';
import { storefrontConfig, storefrontScope } from '@/config';

const favoritesKey = () => `mastererp.storefront.favorites:${storefrontScope()}`;
const readFavoriteIds = () => {
  if (typeof localStorage === 'undefined') return [] as string[];
  try {
    const value: unknown = JSON.parse(localStorage.getItem(favoritesKey()) || '[]');
    return Array.isArray(value) ? value.filter((id): id is string => typeof id === 'string') : [];
  } catch { return []; }
};


function UnavailableProduct() {
  const router = useRouter(), canDismiss = useCanDismiss(), brand = useBrand();
  const { width, height } = useWindowDimensions();
  const insets = useSafeAreaInsets();
  const layout = productAssistantLayout(width, height, storefrontConfig.domain, insets.top, insets.bottom);
  const matching = Platform.OS === 'web' && storefrontConfig.domain === 'tienda-dev.uonify.com';
  const panelStyle: ViewStyle = matching ? { width: layout.width, height: layout.height, maxHeight: '98%', flex: -1, transform: [{translateY: 0}] } : { width: productPanelWidth(width), maxHeight: '94%' };
  const close = () => canDismiss ? router.dismiss() : router.replace('/');
  return <ProductOverlay enabled={matching}><SafeAreaView edges={[]} style={[styles.overlay, matching && { justifyContent: 'flex-end', paddingTop: layout.top, bottom: layout.bottom - 8, paddingBottom: 8 }]}>
    <View style={[styles.sheet, panelStyle]}>
      <View style={styles.topBar}><View /><Pressable onPress={close} style={[styles.iconButton, { backgroundColor: brand.primarySoft }]} accessibilityRole="button" accessibilityLabel={t('Fechar detalhes', 'Cerrar detalle')}><Ionicons name="close" size={22} color={brand.primaryDark} /></Pressable></View>
      <View style={styles.empty}><Text style={[styles.emptyTitle, { color: brand.primaryDark }]}>Producto no disponible</Text><Text style={styles.emptyText}>No encontramos este producto en el catálogo actual.</Text><Pressable onPress={close}><Text style={[styles.backLink, { color: brand.primaryDark }]}>Volver a la tienda</Text></Pressable></View>
    </View>
  </SafeAreaView></ProductOverlay>;
}

const productPanelWidth = (width: number) => Math.max(0, Math.min(375, width - 24));

export default function ProductPage() {
  const { id, presentation } = useLocalSearchParams<{ id: string; presentation?: string }>();
  const sheet = useProductSheetTrail(String(id), presentation, storefrontConfig.domain === 'salascorreia.pt');
  const seenProductIds = useRef(new Set<string>());
  const { catalog } = useStore();
  const product = catalog?.products.find(item => item.id === id);
  if (!product) return <UnavailableProduct />;
  return <ProductDetail key={String(id)} seenProductIds={seenProductIds} product={product} sheet={sheet} />;
}

function ProductDetail({ seenProductIds, product, sheet }: { seenProductIds: RefObject<Set<string>>; product: Product; sheet: ReturnType<typeof useProductSheetTrail> }) {
  const { id, presentation, related } = useLocalSearchParams<{ id: string; presentation?: string; related?: string }>();
  const router = useRouter();
  const canDismiss = useCanDismiss();
  const feedback = useCartFeedback();
  const brand = useBrand();
  const { width, height } = useWindowDimensions();
  const insets = useSafeAreaInsets();
  const { catalog, cart, add } = useStore();
  const { assistantOpen } = useAssistantControls();
  const isSalas = storefrontConfig.domain === 'salascorreia.pt';
  const [quantity, setQuantity] = useState(isSalas ? sheet.initialView.quantity : 1);
  const [activeImage, setActiveImage] = useState(isSalas ? sheet.initialView.activeImage : 0);
  const [descriptionExpanded, setDescriptionExpanded] = useState(false);
  const panelRootRef = useRef<ComponentRef<typeof View>>(null);
  const galleryRef = useRef<ComponentRef<typeof ScrollView>>(null);
  const [favoriteState, setFavoriteState] = useState(() => ({ id: String(id), value: readFavoriteIds().includes(String(id)) }));
  const [adding, setAdding] = useState(false);
  const [addConfirmed,setAddConfirmed]=useState(false);
  const [confirmedQuantity,setConfirmedQuantity]=useState(1);
  const [swipeResult, setSwipeResult] = useState<'add' | 'discard' | null>(null);
  const addingRef = useRef(false);
  const mounted = useRef(true);
  const addFeedbackTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; if (addFeedbackTimer.current) clearTimeout(addFeedbackTimer.current); };
  }, []);
  const productImageRef = useRef<ComponentRef<typeof View>>(null);
  const [swipeX] = useState(() => new Animated.Value(0));
  const [swipeY] = useState(() => new Animated.Value(0));
  useEffect(() => {
    seenProductIds.current.add(String(id));
  }, [id, seenProductIds]);
  const close = () => canDismiss ? router.dismiss() : router.replace('/');
  const rememberView = sheet.remember;
  useEffect(() => { if(isSalas) rememberView({quantity,activeImage}); },[isSalas,quantity,activeImage,rememberView]);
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
  useEffect(()=>{
    if(!isSalas || !addConfirmed)return;
    const timer=setTimeout(()=>setAddConfirmed(false),900);
    return ()=>clearTimeout(timer);
  },[isSalas,addConfirmed]);
  const categoryRef = product?.category_ref;
  const category = categoryRef ? catalog?.categories.find(item => item.slug === categoryRef) : undefined;
  const categoryProducts = categoryRef
    ? catalog?.products.filter(item => item.category_ref === categoryRef) ?? []
    : [];
  const matching = Platform.OS === 'web' && storefrontConfig.domain === 'tienda-dev.uonify.com' && !assistantOpen;
  const layout = productAssistantLayout(width, height, storefrontConfig.domain, insets.top, insets.bottom);
  const panelWidth = matching ? layout.width : productPanelWidth(width);
  const sheetMax = assistantOpen
    ? (Platform.OS === 'web' ? 'min(54%, calc(100% - 11rem))' as ViewStyle['maxHeight'] : '54%')
    : (Platform.OS === 'web' ? 'calc(94% - 5px)' as ViewStyle['maxHeight'] : '94%');
  const panelStyle: ViewStyle = {
    width: panelWidth,
    maxHeight: matching ? '98%' : sheetMax,
    ...(matching ? { height: layout.height, flex: -1 } : {}),
  };
  const panelOffsetY = matching ? 0 : Platform.OS === 'web' ? 17.5 : 15;
  const imageWidth = Math.max(0, panelWidth - 44);
  const cartCount = cart.reduce((count, line) => count + line.quantity, 0);



  const inCart = isSalas ? cart.find(line => cartLineKey(line) === cartLineKey({product,variant:selectedVariant}))?.quantity || 0 : 0;
  const maxQuantity = Math.max(0, saleAvailability(product, selectedVariant) - inCart);
  const available = Boolean((selectedVariant || (!presentation && hasBasePresentation(product))) && maxQuantity > 0);
  const orderQuantity = isSalas && addConfirmed ? confirmedQuantity : Math.min(quantity, Math.max(1, maxQuantity));
  const finalPrice = cartLinePrice({ product, variant: selectedVariant });
  const presentationText = presentationLabel(product, selectedVariant);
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
    feedback.showToast(nextFavorite ? t('Guardado nos favoritos','Agregado a favoritos') : t('Removido dos favoritos','Quitado de favoritos'));
  };
  const addProductToCart = () => {
    if (!available || addingRef.current) return;
    addingRef.current = true;
    setAdding(true);
    try { add(product, orderQuantity, selectedVariant); setConfirmedQuantity(orderQuantity); setAddConfirmed(true); }
    catch {
      addingRef.current = false;
      setAdding(false);setAddConfirmed(false);
      feedback.showToast('No se pudo agregar el producto. Inténtalo de nuevo.', 'error');
      Animated.parallel([
        Animated.spring(swipeX, { toValue: 0, useNativeDriver: true }),
        Animated.spring(swipeY, { toValue: 0, useNativeDriver: true }),
      ]).start();
      return;
    }
    feedback.showToast(isSalas ? 'Adicionado ao carrinho' : 'Agregado al carrito');
    let completed = false;
    const finishAdd = () => {
      if (completed || !mounted.current) return;
      completed = true;
      if (addFeedbackTimer.current) clearTimeout(addFeedbackTimer.current);
      addFeedbackTimer.current = null;
      addingRef.current = false;
      setAdding(false);if(!isSalas)setAddConfirmed(false);
    };
    addFeedbackTimer.current = setTimeout(finishAdd, 900);
    const startFlight = (x: number, y: number, imageWidth: number, imageHeight: number) => {
      if (!mounted.current) return;
      const started = feedback.animateToCart({ x, y, width: imageWidth, height: imageHeight }, images[activeImage] || images[0], finishAdd);
      if (!started) finishAdd();
    };
    if (productImageRef.current) productImageRef.current.measureInWindow(startFlight);
    else finishAdd();
  };

  const settleSwipe = (dx: number, velocityX: number) => {
    const threshold = Math.max(90, panelWidth * 0.24);
    const swipeRight = dx > threshold || (dx > 36 && velocityX > 0.75);
    const swipeLeft = dx < -threshold || (dx < -36 && velocityX < -0.75);
    if (swipeRight && available && !addingRef.current) {
      setSwipeResult('add');
      setTimeout(() => setSwipeResult(null), 850);
      addProductToCart();
      Animated.parallel([
        Animated.spring(swipeX, { toValue: 0, useNativeDriver: true }),
        Animated.spring(swipeY, { toValue: 0, useNativeDriver: true }),
      ]).start();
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
  const panResponder = usePanResponder({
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
          {category?.image_url ? <Image source={{ uri: category.image_url }} style={styles.categoryImage} resizeMode="cover" accessibilityLabel={category.name} /> : null}
          <Text style={[styles.sectionTitle, styles.suggestedHeading, { color: brand.primaryDark }]} accessibilityRole="header">{isSalas ? 'Produtos sugeridos' : 'Productos sugeridos'}</Text>
          <View style={styles.suggestedGrid}>
            {suggestedProducts.slice().sort((a, b) => Number(b.inStock) - Number(a.inStock)).slice(0, 6).map(({ product: item, variant, presentation, image, price, inStock }) => <Pressable key={item.id} style={styles.suggestedCard} onPress={() => router.replace({ pathname: '/product/[id]', params: { id: item.id, ...(variant ? { presentation: variant.key } : {}) } })} accessibilityRole="button" accessibilityLabel={`Ver ${item.name}, ${money(price)}${inStock ? '' : (isSalas ? ', esgotado' : ', agotado')}`}>
              <ProductImage uri={image} style={[styles.suggestedImage, { backgroundColor: brand.primarySoft }]} resizeMode="contain" iconSize={30} />
              <Text numberOfLines={3} style={styles.suggestedName}>{item.name}</Text>
              {presentation && presentation !== item.name ? <Text style={styles.suggestedAvailability}>{presentation}</Text> : null}
              <Text style={[styles.suggestedPrice, { color: brand.primaryDark }]}>{money(price)}</Text>
              {!inStock ? <Text style={styles.suggestedAvailability}>{isSalas ? 'Esgotado' : 'Agotado'}</Text> : null}
            </Pressable>)}
          </View>
        </View> : null;

  if (isSalas) return <SalasProductSheet
    product={product} categoryName={category?.name} variant={selectedVariant}
    panelWidth={panelWidth} images={images} activeImage={activeImage} onImage={setActiveImage}
    galleryRef={galleryRef} productImageRef={productImageRef} favorite={isFavorite} onFavorite={toggleFavorite}
    quantity={orderQuantity} maxQuantity={maxQuantity} available={available} adding={adding} addConfirmed={addConfirmed}
    price={finalPrice} unitSuffix={unit?.sale_unit === 'BOX' || unit?.sale_unit === 'CASE' ? ' / caixa' : ''}
    onOffer={onOffer} money={money} onQuantity={setQuantity} onAdd={addProductToCart}
    cartFull={maxQuantity===0 && saleAvailability(product,selectedVariant)>0}
    onVariant={option => {
      setActiveImage(0); galleryRef.current?.scrollTo({x:0,animated:false});
      router.setParams({presentation:option?.key || ''});
    }}
    onClose={sheet.back} onCart={()=>router.push('/cart')} cartCount={cartCount}
    animateEntrance={sheet.animateEntrance} initialView={sheet.initialView} onViewChange={sheet.remember}
    zoomOpen={sheet.zoomOpen} onZoomOpen={sheet.openZoom} onZoomClose={sheet.closeZoom}
    recommendations={<SuggestedProductsRail items={suggestedProducts.slice().sort((a,b)=>Number(b.inStock)-Number(a.inStock)).slice(0,6)} width={panelWidth-32} money={money} onOpen={sheet.open} initialOffset={sheet.initialView.recommendationsOffset} onOffset={offset=>sheet.remember({recommendationsOffset:offset})}/> }
  />;

  return <ProductOverlay enabled={matching}><SafeAreaView edges={[]} style={[styles.overlay, matching && { justifyContent: 'flex-end', paddingTop: layout.top, bottom: layout.bottom - 8, paddingBottom: 8 }]}>
    <Animated.View ref={panelRootRef} {...panResponder.panHandlers} nativeID="storefront-product-panel" style={animatedSheetStyle}>
      <View style={styles.topBar}>
        <View style={styles.headerButton} />
        <Text style={styles.topTitle} numberOfLines={1}>{category?.name || product.name}</Text>
        <Pressable style={styles.headerButton} onPress={close} hitSlop={6} accessibilityRole="button" accessibilityLabel="Cerrar detalle">
          <Ionicons name="close" size={20} color={brand.primaryDark} />
        </Pressable>
      </View>
      {swipeHints}
      <ScrollView style={styles.scroll} contentContainerStyle={styles.scrollContent} showsVerticalScrollIndicator>
        <View ref={productImageRef} style={[styles.gallery, { backgroundColor: brand.primarySoft, height: imageWidth }]}>
          <ScrollView ref={galleryRef} horizontal pagingEnabled nestedScrollEnabled showsHorizontalScrollIndicator={false}
            onMomentumScrollEnd={event => setActiveImage(Math.max(0, Math.min(images.length - 1, Math.round(event.nativeEvent.contentOffset.x / Math.max(1, imageWidth)))))}>
            {(images.length ? images : [undefined]).map((uri, index) => <View key={uri || `fallback-${index}`} style={[styles.gallerySlide, { width: imageWidth, height: imageWidth }]}>
              <ProductModel uri={index === 0 ? product.attributes?._catalog?.model_url : undefined} name={product.name}
                fallback={<ProductImage uri={uri} style={styles.productImage} iconSize={74} />} />
            </View>)}
          </ScrollView>
          <FavoriteButton style={styles.favoriteButton} selected={isFavorite} color={brand.primaryDark}
            label={isFavorite ? t('Remover dos favoritos','Quitar de favoritos') : t('Guardar nos favoritos','Añadir a favoritos')}
            onPress={toggleFavorite} />
        </View>
        {images.length > 1 && <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.thumbnails}>
          {images.map((uri, index) => <Pressable key={uri} accessibilityRole="button"
            accessibilityLabel={`${t('Ver fotografia', 'Ver fotografía')} ${index + 1}`}
            accessibilityState={{ selected: index === activeImage }}
            onPress={() => { setActiveImage(index); galleryRef.current?.scrollTo({ x: index * imageWidth, animated: true }); }}
            style={[styles.thumbnail, { width: (imageWidth - 20) / 3, borderColor: index === activeImage ? brand.primary : 'transparent' }]}>
            <ProductImage uri={uri} style={styles.productImage} resizeMode="contain" iconSize={24} />
          </Pressable>)}
        </ScrollView>}
        <View style={styles.productInfo}>
          {related === '1' && <Text style={styles.metaText}>{t('Também pode gostar deste produto', 'También te puede interesar este producto')}</Text>}
          <View style={styles.detailHeading}>
            <View style={styles.detailIdentity}>
              <Text accessibilityRole="header" style={styles.title}>{product.name}</Text>
              {product.brand_ref && <Text style={styles.metaText}>{product.brand_ref}</Text>}
              {presentationText && presentationText !== product.name && <Text style={styles.metaText}>{presentationText}</Text>}
            </View>
            <View style={styles.detailPrice}>
              <Text style={[styles.price, { color: onOffer ? colors.offer : colors.ink }]}>{money(finalPrice)}{saleUnitLabel(unit)}</Text>
              {onOffer && <Text style={styles.originalPrice}>{money(product.price)}</Text>}
            </View>
          </View>
          <View style={styles.quantityRow}>
            <Pressable style={styles.stepButton} disabled={!available || orderQuantity >= maxQuantity}
              onPress={() => setQuantity(value => Math.min(maxQuantity, value + 1))}
              accessibilityRole="button" accessibilityLabel={t('Aumentar quantidade','Aumentar cantidad')}>
              <Ionicons name="add-circle-outline" size={24} color={!available || orderQuantity >= maxQuantity ? colors.muted : brand.primaryDark} />
            </Pressable>
            <Text accessibilityLiveRegion="polite" style={[styles.quantity, { borderColor: brand.primaryDark }]}>{orderQuantity}</Text>
            <Pressable style={styles.stepButton} disabled={!available || orderQuantity <= 1}
              onPress={() => setQuantity(value => Math.max(1, value - 1))}
              accessibilityRole="button" accessibilityLabel={t('Diminuir quantidade','Disminuir cantidad')}>
              <Ionicons name="remove-circle-outline" size={24} color={!available || orderQuantity <= 1 ? colors.muted : brand.primaryDark} />
            </Pressable>
            {!available && <Text style={styles.metaText}>{t('Esgotado', 'Agotado')}</Text>}
          </View>
          {variants.length > 0 && <View style={styles.presentationOptions}>
            <Text style={styles.metaText}>{t('Apresentação', 'Presentación')}</Text>
            <View style={styles.presentationRow}>
              {[...(hasBasePresentation(product) ? [undefined] : []), ...variants].map(option => <Pressable key={option?.key || 'base'}
                accessibilityRole="button" accessibilityState={{ selected: option?.key === selectedVariant?.key }}
                style={[styles.presentationOption, { borderColor: option?.key === selectedVariant?.key ? brand.primary : colors.line }]}
                onPress={() => {
                  setActiveImage(0); galleryRef.current?.scrollTo({ x: 0, animated: false });
                  router.replace({ pathname: '/product/[id]', params: { id: product.id, ...(option ? { presentation: option.key } : {}) } });
                }}>
                <Text style={styles.metaText}>{presentationLabel(product, option) || product.name}</Text>
              </Pressable>)}
            </View>
          </View>}
          <View style={styles.descriptionBlock}>
            <Text style={styles.description} numberOfLines={descriptionExpanded ? undefined : 3}>
              {product.description?.trim() || t('Sem detalhes adicionais publicados.', 'Sin detalles adicionales publicados.')}
            </Text>
            {product.description && product.description.trim().length > 110 && <Pressable style={styles.readMore}
              accessibilityRole="button" accessibilityState={{ expanded: descriptionExpanded }}
              onPress={() => setDescriptionExpanded(value => !value)}>
              <Text style={styles.readMoreText}>{descriptionExpanded ? t('Ler menos', 'Leer menos') : t('Ler mais', 'Leer más')}</Text>
              <Ionicons name={descriptionExpanded ? 'chevron-up' : 'chevron-down'} size={14} color={brand.primaryDark} />
            </Pressable>}
          </View>
          <Pressable style={[styles.addButton, { backgroundColor: brand.primary }, (!available || adding) && styles.disabled]}
            disabled={!available || adding} onPress={() => addProductToCart()} accessibilityRole="button"
            accessibilityLabel={available ? `${t('Adicionar','Agregar')} ${orderQuantity} ${t('ao carrinho','al carrito')}` : t('Produto esgotado','Producto agotado')}
            accessibilityState={{ disabled: !available || adding, busy: adding }}>
            {adding && <ActivityIndicator size="small" color={brand.onPrimary} />}
            <Text style={[styles.addText, { color: brand.onPrimary }]}>{!available ? t('Produto esgotado','Producto agotado') : adding ? t('A adicionar…','Agregando…') : t('Adicionar ao carrinho','Agregar al carrito')}</Text>
          </Pressable>
        </View>
        {recommendations}
      </ScrollView>
      {Platform.OS === 'web' && storefrontConfig.domain === 'tienda-dev.uonify.com' && <ScrollArrows root={panelRootRef} />}
    </Animated.View>
    {swipeDecision}
  </SafeAreaView></ProductOverlay>;
}

const styles = StyleSheet.create({
  overlay: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 10,
    paddingTop: 10,
    paddingBottom: 28,
    backgroundColor: '#20212438',
    zIndex: 110,
    elevation: 110,
    ...Platform.select({
      web: { position: 'fixed' as ViewStyle['position'], top: 0, left: 0, right: 0, bottom: 0 },
      default: {},
    }),
  },
  sheet: { flex: 1, overflow: 'hidden', alignSelf: 'center', borderRadius: 26, backgroundColor: '#fff', shadowColor: colors.ink, shadowOpacity: 0.18, shadowRadius: 24, shadowOffset: { width: 0, height: 10 }, elevation: 16, transform: [{ translateY: 15 }] },
  topBar: { minHeight: 78, flexDirection: 'row', alignItems: 'center', gap: 12, paddingHorizontal: 22 },
  topTitle: { flex: 1, color: colors.ink, fontSize: 23, lineHeight: 28, textAlign: 'center', fontWeight: '500' },
  headerButton: { width: 36, height: 36, borderRadius: 18, alignItems: 'center', justifyContent: 'center' },
  thumbnails: { paddingHorizontal: 22, paddingTop: 10, gap: 10 },
  thumbnail: { height: 58, borderRadius: 5, overflow: 'hidden', borderWidth: 1, backgroundColor: colors.canvas },
  detailHeading: { flexDirection: 'row', alignItems: 'flex-start', gap: 14 },
  detailIdentity: { flex: 1, minWidth: 0, gap: 4 },
  detailPrice: { alignItems: 'flex-end', flexShrink: 1 },
  metaText: { color: colors.text, fontSize: 13, lineHeight: 19 },
  quantityRow: { flexDirection: 'row', alignItems: 'center', gap: 2 },
  descriptionBlock: { gap: 6, paddingTop: 8 },
  readMore: { minHeight: 44, alignSelf: 'flex-start', flexDirection: 'row', alignItems: 'center', gap: 8 },
  readMoreText: { color: colors.ink, fontSize: 13, textDecorationLine: 'underline' },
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
  gallery: { marginHorizontal: 22, marginTop: 8, overflow: 'hidden', borderRadius: 18 },
  gallerySlide: { alignItems: 'center', justifyContent: 'center' },
  productImage: { width: '100%', height: '100%' },
  favoriteButton: { position: 'absolute', top: 10, right: 10, width: 44, height: 44, alignItems: 'center', justifyContent: 'center', borderRadius: 22, borderWidth: 1, borderColor: colors.line, backgroundColor: '#ffffffeb', elevation: 2 },
  productInfo: { paddingHorizontal: 22, paddingTop: 28, gap: 14 },
  title: { color: colors.ink, fontSize: 22, lineHeight: 28, fontWeight: '500' },
  presentationOptions: { gap: 8, marginTop: 14 },
  presentationRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  presentationOption: { minHeight: 44, borderWidth: 1, borderRadius: 12, paddingHorizontal: 12, paddingVertical: 8, justifyContent: 'center' },
  price: { fontSize: 20, lineHeight: 28, fontWeight: '500' },
  originalPrice: { color: colors.muted, fontSize: 12, textDecorationLine: 'line-through' },
  sectionTitle: { fontSize: 16, fontWeight: '900' },
  description: { color: colors.text, fontSize: 13, lineHeight: 19 },
  categoryBanner: { marginTop: 24, marginHorizontal: 16, overflow: 'hidden', borderRadius: 18, borderWidth: 1, borderColor: colors.line },
  categoryImage: { width: '100%', aspectRatio: 16 / 9 },
  suggestedHeading: { marginHorizontal: 12, marginTop: 12, marginBottom: 10 },
  suggestedGrid: { flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'space-between', rowGap: 8, paddingHorizontal: 10, paddingBottom: 10 },
  suggestedCard: { width: '48%', overflow: 'hidden', paddingBottom: 8, borderWidth: 1, borderColor: colors.line, borderRadius: 12, backgroundColor: '#fff' },
  suggestedImage: { width: '100%', height: 84 },
  suggestedName: { marginTop: 6, paddingHorizontal: 8, color: colors.text, fontSize: 12, lineHeight: 16, fontWeight: '800' },
  suggestedPrice: { marginTop: 3, paddingHorizontal: 8, fontSize: 12, fontWeight: '900' },
  suggestedAvailability: { marginTop: 3, paddingHorizontal: 8, color: colors.muted, fontSize: 11 },
  stepButton: { width: 36, height: 44, alignItems: 'center', justifyContent: 'center' },
  quantity: { minWidth: 32, paddingHorizontal: 6, paddingVertical: 3, borderWidth: 1, color: colors.ink, fontSize: 15, textAlign: 'center' },
  addButton: { minHeight: 58, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, borderRadius: 15 },
  addText: { fontSize: 16, fontWeight: '600' },
  disabled: { opacity: 0.5 },
  empty: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 24 },
  emptyTitle: { fontSize: 20, fontWeight: '900' },
  emptyText: { marginTop: 8, color: colors.text, fontSize: 12, textAlign: 'center' },
  backLink: { marginTop: spacing.md, fontWeight: '900' },
});
