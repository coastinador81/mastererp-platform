import Ionicons from '@expo/vector-icons/Ionicons';
import { activePresentations, hasBasePresentation, presentationLabel } from '../standalone-presentations';
import { useRouter } from 'expo-router';
import { useCallback, useEffect, useMemo, useRef, useState, type ComponentRef } from 'react';
import { ActivityIndicator, PanResponder, Pressable, StyleSheet, Text, View, type GestureResponderEvent, type ViewStyle } from 'react-native';
import { colors, radii } from '../theme';
import { cartLineKey, cartLinePrice, saleAvailability, variantImageUrl, type Product, type ProductVariant } from '../types';
import { useStore } from '../store/StoreProvider';
import { useBrand } from '../brand';
import { formatStoreMoney, storeCurrency } from '../money';
import { ProductImage } from './ProductImage';
import { useCartFeedback } from './CartFeedback';

const dragSurfaceStyle = { touchAction: 'none' } as unknown as ViewStyle;

export function ProductCard({ product, standaloneVariant, width, featured = false, compact = false, row = false, rowAccent, alternate = false, searchResult }: { product: Product; standaloneVariant?: ProductVariant; width: number | string; featured?: boolean; compact?: boolean; row?: boolean; rowAccent?: string; alternate?: boolean; searchResult?: { favorite: boolean; toggleFavorite: () => void; ink: string } }) {
  const router = useRouter();
  const { catalog, add } = useStore();
  const feedback = useCartFeedback();
  const money = (value: number) => formatStoreMoney(value, storeCurrency(catalog));
  const brand = useBrand();
  const variant = standaloneVariant ?? (hasBasePresentation(product) ? undefined : activePresentations(product)[0]);
  const name = product.name;
  const label = presentationLabel(product, variant);
  const presentation = label === name ? undefined : label;
  const image = variantImageUrl({ product, variant });
  const addButtonRef = useRef<ComponentRef<typeof View>>(null);
  const addLock = useRef(false);
  const suppressProductTapRef = useRef(false);
  const suppressTapTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const [adding, setAdding] = useState(false);
  const openProduct = () => {
    if (suppressProductTapRef.current) return;
    router.push({ pathname: '/product/[id]', params: { id: product.id, ...(variant ? { presentation: variant.key } : {}) } });
  };
  const available = Boolean((variant || hasBasePresentation(product)) && saleAvailability(product, variant) > 0);
  const price = cartLinePrice({ product, variant });
  const onOffer = !variant && price < product.price;
  const discount = onOffer ? Math.round((1 - price / product.price) * 100) : 0;
  const lineKey = cartLineKey({ product, variant });

  const performAdd = useCallback((animate: boolean) => {
    if (!available || addLock.current || !feedback.claimAdd(lineKey)) return;
    addLock.current = true;
    setAdding(true);
    if (animate) addButtonRef.current?.measureInWindow((x, y, buttonWidth, buttonHeight) => feedback.animateToCart({ x, y, width: buttonWidth, height: buttonHeight }, image || undefined));
    try {
      add(product, 1, variant);
      feedback.showToast('Agregado al carrito');
      setTimeout(() => {
        feedback.releaseAdd(lineKey);
        addLock.current = false;
        setAdding(false);
      }, 560);
    } catch {
      feedback.releaseAdd(lineKey);
      addLock.current = false;
      setAdding(false);
      feedback.showToast('No se pudo agregar el producto. Inténtalo de nuevo.', 'error');
    }
  }, [add, available, feedback, image, lineKey, product, variant]);
  const addOne = (event: GestureResponderEvent) => { event.stopPropagation(); performAdd(true); };
  const holdTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const dragging = useRef(false);
  const holdPoint = useRef({ x: 0, y: 0 });
  const [dragArmed, setDragArmed] = useState(false);
  const dropPending = useRef(false);
  const suppressProductTap = useCallback(() => {
    suppressProductTapRef.current = true;
    if (suppressTapTimer.current) clearTimeout(suppressTapTimer.current);
    suppressTapTimer.current = setTimeout(() => { suppressProductTapRef.current = false; }, 1200);
  }, []);
  const beginHold = useCallback((point: { pageX?: number; pageY?: number; clientX?: number; clientY?: number; touches?: readonly { pageX: number; pageY: number; clientX?: number; clientY?: number }[]; changedTouches?: readonly { pageX: number; pageY: number; clientX?: number; clientY?: number }[] }) => {
    if (!available) return;
    setDragArmed(false);
    const touch = point.changedTouches?.[0] ?? point.touches?.[0];
    holdPoint.current = { x: touch?.clientX ?? point.clientX ?? touch?.pageX ?? point.pageX ?? 0, y: touch?.clientY ?? point.clientY ?? touch?.pageY ?? point.pageY ?? 0 };
    if (holdTimer.current) clearTimeout(holdTimer.current);
    holdTimer.current = setTimeout(() => {
      setDragArmed(true);
      suppressProductTap();
      feedback.startDrag(holdPoint.current, image || undefined);
      feedback.showToast('Arrastra el producto hasta el carrito.');
    }, 480);
  }, [available, feedback, image, suppressProductTap]);
  const endHold = useCallback(() => {
    if (holdTimer.current) clearTimeout(holdTimer.current);
    holdTimer.current = null;
    setDragArmed(false);
    if (!dragging.current) {
      feedback.clearDrag();
    }
  }, [feedback]);
  const dropAtCart = useCallback((point: { x: number; y: number }) => {
    if (dropPending.current) return;
    dropPending.current = true;
    dragging.current = false;
    suppressProductTap();
    setDragArmed(false);
    void feedback.isOverCart(point).then(overCart => {
      if (overCart) performAdd(false);
      else feedback.showToast('Suelta el producto sobre el carrito para agregarlo.');
    }).finally(() => {
      feedback.clearDrag();
      dropPending.current = false;
    });
  }, [feedback, performAdd, suppressProductTap]);
  useEffect(() => () => {
    if (holdTimer.current) clearTimeout(holdTimer.current);
    if (suppressTapTimer.current) clearTimeout(suppressTapTimer.current);
  }, []);
  // PanResponder stores these callbacks and invokes them on gestures, not during render.
  // eslint-disable-next-line react-hooks/refs
  const dragResponder = useMemo(() => PanResponder.create({
    onMoveShouldSetPanResponder: (_, gesture) => dragArmed && available && (Math.abs(gesture.dx) + Math.abs(gesture.dy) > 5),
    onPanResponderTerminationRequest: () => false,
    onPanResponderGrant: (_, gesture) => {
      dragging.current = true;
      setDragArmed(true);
      feedback.startDrag({ x: gesture.x0, y: gesture.y0 }, image || undefined);
    },
    onPanResponderMove: (_, gesture) => {
      suppressProductTap();
      feedback.moveDrag({ x: gesture.moveX, y: gesture.moveY });
    },
    onPanResponderRelease: (_, gesture) => {
      endHold();
      dropAtCart({ x: gesture.moveX, y: gesture.moveY });
    },
    onPanResponderTerminate: () => {
      dragging.current = false;
      setDragArmed(false);
      endHold();
      feedback.clearDrag();
    },
  }), [available, dragArmed, dropAtCart, endHold, feedback, image, suppressProductTap]);
  const dragPointerHandlers = {
    onPointerDown: (event: { nativeEvent: { pageX: number; pageY: number; clientX?: number; clientY?: number } }) => {
      beginHold(event.nativeEvent);
    },
    onPointerMove: (event: { nativeEvent: { pageX: number; pageY: number; clientX?: number; clientY?: number } }) => {
      if (!dragArmed || !available) return;
      if (!dragging.current) { dragging.current = true; setDragArmed(true); }
      suppressProductTap();
      feedback.moveDrag({ x: event.nativeEvent.clientX ?? event.nativeEvent.pageX, y: event.nativeEvent.clientY ?? event.nativeEvent.pageY });
    },
    onPointerUp: (event: { nativeEvent: { pageX: number; pageY: number; clientX?: number; clientY?: number } }) => {
      if (dragging.current) dropAtCart({ x: event.nativeEvent.clientX ?? event.nativeEvent.pageX, y: event.nativeEvent.clientY ?? event.nativeEvent.pageY });
      else endHold();
    },
    onPointerCancel: () => { dragging.current = false; endHold(); feedback.clearDrag(); },
  };

  if (searchResult) return <View style={[styles.searchCard, dragArmed && styles.dragArmed]} {...dragResponder.panHandlers} {...dragPointerHandlers} onTouchStart={event => beginHold(event.nativeEvent as unknown as Parameters<typeof beginHold>[0])} onTouchEnd={endHold} onTouchCancel={endHold}>
    <Pressable style={[styles.searchImage, dragSurfaceStyle]} accessibilityRole="link" accessibilityLabel={`Ver ${name}`} onPress={openProduct}>
      <ProductImage uri={image} style={styles.image} iconSize={28} />
    </Pressable>
    <View style={styles.searchBody}>
      <View style={styles.searchHeading}>
        <Pressable style={styles.searchName} accessibilityRole="link" onPress={openProduct}>
          <Text style={styles.searchTitle} numberOfLines={2}>{name}</Text>
        </Pressable>
        <Pressable accessibilityRole="button" accessibilityState={{ selected: searchResult.favorite }}
          accessibilityLabel={searchResult.favorite ? `Remover ${name} dos favoritos` : `Guardar ${name} nos favoritos`}
          onPress={searchResult.toggleFavorite} hitSlop={6}>
          <Ionicons name={searchResult.favorite ? 'heart' : 'heart-outline'} size={25}
            color={searchResult.favorite ? '#c92d32' : searchResult.ink} />
        </Pressable>
      </View>
      {presentation && <Text style={styles.searchDescription}>{presentation}</Text>}
      {product.description?.trim() ? <Text style={styles.searchDescription} numberOfLines={2}>{product.description.trim()}</Text> : null}
      <View style={styles.searchPriceRow}>
        <Pressable ref={addButtonRef} accessibilityRole="button" disabled={!available || adding}
          accessibilityState={{ disabled: !available || adding, busy: adding }} style={styles.searchBuy} onPress={addOne}>
          <Ionicons name="cart-outline" size={15} color={searchResult.ink} />
          <Text style={styles.searchBuyText}>{!available ? 'Esgotado' : adding ? 'A adicionar…' : 'Adicionar ao carrinho'}</Text>
        </Pressable>
        <Text style={styles.searchBuyText}>{money(price)}</Text>
      </View>
    </View>
  </View>;

  if (row) return <View style={[styles.card, styles.listCard, alternate && styles.listCardAlternate, dragArmed && styles.dragArmed, { width }]} {...dragResponder.panHandlers} {...dragPointerHandlers} onTouchStart={event => beginHold(event.nativeEvent as unknown as Parameters<typeof beginHold>[0])} onTouchEnd={endHold} onTouchCancel={endHold}>
    <Pressable style={[styles.listImage, dragSurfaceStyle]} onPress={openProduct} accessibilityRole="button" accessibilityLabel={`Ver foto de ${name}`}>
      <ProductImage uri={image} style={styles.image} iconSize={32} />
    </Pressable>
    <View style={styles.listContent}>
      <View style={styles.listHeading}>
        <Text style={styles.listName} numberOfLines={2}>{name}</Text>
        {presentation ? <Text style={styles.presentation}>{presentation}</Text> : null}
        <Pressable onPress={openProduct} accessibilityRole="link" accessibilityLabel={`Ver mais sobre ${name}`} style={styles.listMore}>
          <Text style={styles.listMoreLabel}>Ver mais</Text>
        </Pressable>
      </View>
      <View style={styles.listDetails}>
        {product.description?.trim() ? <Text style={styles.listDescription} numberOfLines={3}>{product.description.trim()}</Text> : null}
        <Pressable ref={addButtonRef} onPress={addOne} disabled={!available || adding}
          accessibilityRole="button" accessibilityLabel={available ? `Adicionar ${name} ao carrinho por ${money(price)}` : `${name} indisponível`}
          accessibilityState={{ disabled: !available || adding, busy: adding }} style={styles.listBuy}>
          <View style={[styles.listPill, { backgroundColor: available ? (rowAccent ?? brand.secondary) : '#6B7280' }]}>
            <Text style={styles.listPrice}>{available ? money(price) : 'Esgotado'}</Text>
            {adding ? <ActivityIndicator size="small" color="#fff" /> : available ? <Ionicons name="cart-outline" size={14} color="#fff" /> : null}
          </View>
        </Pressable>
      </View>
    </View>
  </View>;

  return <View style={[styles.card, featured && styles.featuredCard, dragArmed && styles.dragArmed, { width }]} {...dragResponder.panHandlers} {...dragPointerHandlers} onTouchStart={event => beginHold(event.nativeEvent as unknown as Parameters<typeof beginHold>[0])} onTouchEnd={endHold} onTouchCancel={endHold}>
    <View style={[styles.cardMain, featured && styles.featuredMain]}>
      <View style={[styles.imageWrap, featured && styles.featuredImage, compact && styles.compactImage]}>
        <Pressable style={[styles.imageTapArea, dragSurfaceStyle]} onPress={openProduct} accessibilityRole="button" accessibilityLabel={`Ver foto de ${name}`}>
          <ProductImage uri={image} style={styles.image} iconSize={48} />
          {onOffer ? <View style={[styles.offer, { backgroundColor: '#F7F8FA' }]}><Text style={[styles.offerText, { color: colors.offer }]}>{discount > 0 ? `-${discount}%` : 'Oferta'}</Text></View> : null}
        </Pressable>
        <Pressable ref={addButtonRef} style={[styles.addButton, adding && styles.adding]} onPress={addOne} disabled={!available || adding} accessibilityRole="button" accessibilityLabel={available ? `Agregar ${name} al carrito` : `${name} no disponible`} accessibilityState={{ disabled: !available || adding, busy: adding }}>
          <View style={[styles.addButtonFace, { backgroundColor: available ? '#FFC928' : '#e6e9e5' }]}>
            {adding ? <ActivityIndicator size="small" color="#003B71" /> : <Ionicons name="add" size={16} color={available ? '#003B71' : colors.muted} />}
          </View>
        </Pressable>
      </View>
      <Pressable style={[styles.copy, featured && styles.featuredCopy, compact && styles.compactCopy]} onPress={openProduct} accessibilityRole="button" accessibilityLabel={`Ver ${name}, ${available ? 'disponible' : 'agotado'}, ${money(price)}`}>
        <View style={styles.meta}><View style={styles.availability}><View style={[styles.dot, { backgroundColor: available ? brand.primaryDark : colors.muted }]} /><Text style={[styles.availabilityText, { color: available ? brand.primaryDark : colors.muted }]}>{available ? 'Disponible' : 'Agotado'}</Text></View>{product.brand_ref ? <Text style={[styles.brand, { color: brand.primaryDark }]} numberOfLines={1}>{product.brand_ref}</Text> : null}</View>
        <Text style={[styles.name, featured && styles.featuredName, compact && styles.compactName]} numberOfLines={2}>{name}</Text>
        {presentation ? <Text style={styles.presentation}>{presentation}</Text> : null}
        <View style={styles.bottom}>
          <Text style={[styles.price, onOffer && { color: colors.offer }, compact && styles.compactPrice]} numberOfLines={1}>{money(price)}</Text>
          {onOffer ? <Text style={styles.oldPrice} numberOfLines={1}>{money(product.price)}</Text> : null}
        </View>
      </Pressable>
    </View>
  </View>;
}

const styles = StyleSheet.create({
  searchCard: { flexDirection: 'row', alignItems: 'flex-start', gap: 16, paddingVertical: 16 },
  searchImage: { width: '25%', maxWidth: 100, aspectRatio: 1, borderRadius: 10, overflow: 'hidden', backgroundColor: colors.surface },
  searchBody: { flex: 1, minWidth: 0, gap: 5 },
  searchHeading: { flexDirection: 'row', alignItems: 'flex-start', gap: 8 },
  searchName: { flex: 1, minWidth: 0 },
  searchTitle: { color: colors.ink, fontSize: 20, fontWeight: '600' },
  searchDescription: { color: '#555', fontSize: 13, lineHeight: 17 },
  searchPriceRow: { flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', marginTop: 4, gap: 6 },
  searchBuy: { flexDirection: 'row', alignItems: 'center', gap: 5, minHeight: 36 },
  searchBuyText: { color: colors.ink, fontSize: 12 },

  card: { position: 'relative', overflow: 'hidden', backgroundColor: colors.surface, borderRadius: 18 },
  dragArmed: { borderWidth: 2, borderColor: '#FFC928' },
  listCard: { flexDirection: 'row', minHeight: 96, borderRadius: 12, backgroundColor: '#fff' },
  listCardAlternate: { backgroundColor: '#effafd' },
  listImage: { width: '28.5%', minHeight: 96, borderRadius: 11, overflow: 'hidden' },
  listContent: { flex: 1, minWidth: 0, paddingHorizontal: 10, paddingVertical: 5, justifyContent: 'center' },
  listHeading: { flexDirection: 'row', alignItems: 'center', gap: 4 },
  listName: { flex: 1, color: '#202124', fontSize: 16, lineHeight: 19, fontWeight: '900' },
  listMore: { minHeight: 28, justifyContent: 'center', paddingLeft: 4 },
  listMoreLabel: { color: '#003B71', fontSize: 10, fontWeight: '900' },
  listDetails: { flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'flex-end', alignItems: 'center', gap: 4 },
  listDescription: { flex: 1, minWidth: 90, backgroundColor: '#F7F8FA', borderRadius: 24, paddingHorizontal: 10, paddingVertical: 5, color: '#202124', fontSize: 10, lineHeight: 13 },
  listBuy: { minHeight: 44, justifyContent: 'center' },
  listPill: { flexDirection: 'row', alignItems: 'center', gap: 4, borderRadius: 20, paddingHorizontal: 7, paddingVertical: 4 },
  listPrice: { color: '#fff', fontSize: 10, fontWeight: '900' },
  featuredCard: { minHeight: 164, flexDirection: 'row', borderWidth: 1, borderColor: '#E5E7EB', shadowColor: '#202124', shadowOpacity: .06, shadowRadius: 16, shadowOffset: { width: 0, height: 8 } },
  cardMain: { flex: 1 },
  featuredMain: { flexDirection: 'row' },
  imageWrap: { position: 'relative', height: 158, overflow: 'hidden', alignItems: 'center', justifyContent: 'center', borderRadius: 18, backgroundColor: '#F7F8FA' },
  featuredImage: { width: '42%', height: 164, borderTopRightRadius: 0, borderBottomRightRadius: 0 },
  compactImage: { height: 104, borderBottomLeftRadius: 0, borderBottomRightRadius: 0 },
  imageTapArea: { width: '100%', height: '100%' },
  image: { width: '100%', height: '100%' },
  offer: { position: 'absolute', left: 10, top: 10, paddingHorizontal: 9, paddingVertical: 5, borderRadius: radii.pill, backgroundColor: colors.surface },
  offerText: { color: colors.primaryDark, fontSize: 10, fontWeight: '900' },
  copy: { paddingTop: 8, paddingHorizontal: 3, paddingBottom: 12 },
  featuredCopy: { flex: 1, justifyContent: 'center', paddingHorizontal: 12, paddingTop: 14, paddingBottom: 14 },
  compactCopy: { paddingHorizontal: 9, paddingTop: 7, paddingBottom: 12 },
  meta: { minHeight: 14, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 5 },
  availability: { flexDirection: 'row', alignItems: 'center', gap: 5 },
  dot: { width: 6, height: 6, borderRadius: 3 },
  availabilityText: { fontSize: 9, fontWeight: '800' },
  brand: { flexShrink: 1, fontSize: 8, fontWeight: '800', textTransform: 'uppercase', letterSpacing: 0.6, textAlign: 'right' },
  name: { marginTop: 4, color: '#202124', fontSize: 13, lineHeight: 18, fontWeight: '800' },
  presentation: { color: colors.muted, fontSize: 12, lineHeight: 16 },
  featuredName: { fontSize: 16, lineHeight: 21 },
  compactName: { fontSize: 12, lineHeight: 15 },
  bottom: { marginTop: 6, flexDirection: 'row', alignItems: 'baseline', gap: 5 },
  price: { flexShrink: 1, color: '#202124', fontSize: 16, fontWeight: '900' },
  compactPrice: { fontSize: 14 },
  oldPrice: { flexShrink: 1, color: colors.muted, fontSize: 9, textDecorationLine: 'line-through' },
  addButton: { position: 'absolute', zIndex: 2, right: 0, bottom: 0, width: 32, height: 32, alignItems: 'center', justifyContent: 'center' },
  addButtonFace: { width: 24, height: 24, alignItems: 'center', justifyContent: 'center', borderRadius: 12 },
  adding: { opacity: .8 },
});
