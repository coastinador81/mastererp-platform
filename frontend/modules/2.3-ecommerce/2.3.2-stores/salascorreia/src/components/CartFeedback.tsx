import { createPortal } from 'react-dom';
import { useSalasDesktop } from '../useSalasDesktop';
import Ionicons from '@expo/vector-icons/Ionicons';
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ComponentRef, type PropsWithChildren } from 'react';
import { AccessibilityInfo, Animated, Image, Platform, StyleSheet, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { bottomNavHeight } from '../theme';
import { useBrand } from '../brand';

type Rect = { x: number; y: number; width: number; height: number };
type Point = { x: number; y: number };
type MeasureTarget = (callback: (rect: Rect) => void) => void;
type ToastKind = 'success' | 'error';
type CartFeedbackValue = {
  lastCartLine: string | null;
  showCartForLine: (key: string) => void;
  registerCartTarget: (rect: Rect, onArrival?: () => void, measureTarget?: MeasureTarget) => void;
  animateToCart: (origin: Rect, imageUrl?: string, onArrival?: () => void) => boolean;
  startDrag: (point: Point, imageUrl?: string) => void;
  moveDrag: (point: Point) => void;
  clearDrag: () => void;
  isOverCart: (point: Point) => Promise<boolean>;
  showToast: (message: string, kind?: ToastKind) => void;
  claimAdd: (key: string) => boolean;
  releaseAdd: (key: string) => void;
};

const CartFeedbackContext = createContext<CartFeedbackValue | null>(null);

export function useCartFeedback() {
  const value = useContext(CartFeedbackContext);
  if (!value) throw new Error('CartFeedbackProvider no está disponible.');
  return value;
}

export function CartFeedbackProvider({ children }: PropsWithChildren) {
  const insets = useSafeAreaInsets();
  const desktop = useSalasDesktop();
  const [lastCartLine, showCartForLine] = useState<string | null>(null);
  const brand = useBrand();
  const containerRef = useRef<ComponentRef<typeof View>>(null);
  const cartTarget = useRef<Rect | null>(null);
  const measureCartTarget = useRef<MeasureTarget | undefined>(undefined);
  const cartArrival = useRef<(() => void) | undefined>(undefined);
  const pendingAdds = useRef(new Set<string>());
  const [translate] = useState(() => new Animated.ValueXY());
  const [scale] = useState(() => new Animated.Value(1));
  const [opacity] = useState(() => new Animated.Value(1));
  const [flight, setFlight] = useState<{ imageUrl?: string; imageFailed?: boolean } | null>(null);
  const [dragPreview, setDragPreview] = useState<{ imageUrl?: string } | null>(null);
  const [dragPosition] = useState(() => new Animated.ValueXY());
  const dragRootOffset = useRef<Point>({ x: 0, y: 0 });
  const [toast, setToast] = useState<{ message: string; kind: ToastKind } | null>(null);
  const [reducedMotion, setReducedMotion] = useState(false);
  const reducedMotionRef = useRef(reducedMotion);
  const toastTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => { reducedMotionRef.current = reducedMotion; }, [reducedMotion]);

  useEffect(() => {
    if (Platform.OS === 'web' && typeof window !== 'undefined' && window.matchMedia) {
      const preference = window.matchMedia('(prefers-reduced-motion: reduce)');
      const update = () => { reducedMotionRef.current = preference.matches; setReducedMotion(preference.matches); };
      update();
      preference.addEventListener?.('change', update);
      return () => preference.removeEventListener?.('change', update);
    }
    let active = true;
    void AccessibilityInfo.isReduceMotionEnabled().then(value => { if (active) { reducedMotionRef.current = value; setReducedMotion(value); } });
    const subscription = AccessibilityInfo.addEventListener('reduceMotionChanged', value => { reducedMotionRef.current = value; setReducedMotion(value); });
    return () => { active = false; subscription.remove(); };
  }, []);

  useEffect(() => () => { if (toastTimer.current) clearTimeout(toastTimer.current); }, []);

  const showToast = useCallback((message: string, kind: ToastKind = 'success') => {
    setToast({ message, kind });
    if (toastTimer.current) clearTimeout(toastTimer.current);
    toastTimer.current = setTimeout(() => setToast(null), 1800);
  }, []);

  const registerCartTarget = useCallback((rect: Rect, onArrival?: () => void, measureTarget?: MeasureTarget) => {
    cartTarget.current = rect;
    cartArrival.current = onArrival;
    measureCartTarget.current = measureTarget;
  }, []);
  const animateToCart = useCallback((origin: Rect, imageUrl?: string, onArrival?: () => void) => {
      if ((!cartTarget.current && !measureCartTarget.current) || !containerRef.current || origin.width <= 0 || origin.height <= 0) return false;
      const reduce = reducedMotionRef.current;
      const pulseCart = cartArrival.current;
      const animate = (target: Rect) => containerRef.current?.measureInWindow((rootX, rootY) => {
        const size = 42;
        const startX = origin.x - rootX + origin.width / 2 - size / 2;
        const startY = origin.y - rootY + origin.height / 2 - size / 2;
        const endX = target.x - rootX + target.width / 2 - size / 2;
        const endY = target.y - rootY + target.height / 2 - size / 2;
        translate.setValue({ x: startX, y: startY });
        scale.setValue(reduce ? 1 : .8);
        opacity.setValue(1);
        setFlight({ imageUrl });
        requestAnimationFrame(() => Animated.parallel([
          Animated.timing(translate, { toValue: { x: endX, y: endY }, duration: reduce ? 1 : 520, useNativeDriver: true }),
          Animated.sequence([
            Animated.timing(scale, { toValue: 1.05, duration: reduce ? 1 : 260, useNativeDriver: true }),
            Animated.timing(scale, { toValue: .18, duration: reduce ? 1 : 260, useNativeDriver: true }),
          ]),
          Animated.timing(opacity, { toValue: 0, duration: reduce ? 1 : 520, useNativeDriver: true }),
        ]).start(({ finished }) => {
          if (!finished) return;
          setFlight(null);
          pulseCart?.();
          onArrival?.();
        }));
      });
      const measure = measureCartTarget.current;
      if (measure) measure(animate);
      else if (cartTarget.current) animate(cartTarget.current);
      return true;
    }, [opacity, scale, translate]);
  const startDrag = useCallback((point: Point, imageUrl?: string) => {
    containerRef.current?.measureInWindow((rootX, rootY) => {
      dragRootOffset.current = { x: rootX, y: rootY };
      dragPosition.setValue({ x: point.x - rootX - 24, y: point.y - rootY - 24 });
      setDragPreview({ imageUrl });
    });
  }, [dragPosition]);
  const moveDrag = useCallback((point: Point) => {
    dragPosition.setValue({ x: point.x - dragRootOffset.current.x - 24, y: point.y - dragRootOffset.current.y - 24 });
  }, [dragPosition]);
  const clearDrag = useCallback(() => setDragPreview(null), []);
  const isOverCart = useCallback((point: Point) => new Promise<boolean>(resolve => {
    const contains = (target: Rect) => resolve(point.x >= target.x && point.x <= target.x + target.width && point.y >= target.y && point.y <= target.y + target.height);
    if (measureCartTarget.current) measureCartTarget.current(contains);
    else if (cartTarget.current) contains(cartTarget.current);
    else resolve(false);
  }), []);
  const claimAdd = useCallback((key: string) => {
      if (pendingAdds.current.has(key)) return false;
      pendingAdds.current.add(key);
      return true;
    }, []);
  const releaseAdd = useCallback((key: string) => { pendingAdds.current.delete(key); }, []);
  const value = useMemo<CartFeedbackValue>(() => ({ lastCartLine, showCartForLine, registerCartTarget, animateToCart, startDrag, moveDrag, clearDrag, isOverCart, showToast, claimAdd, releaseAdd }), [lastCartLine, registerCartTarget, animateToCart, startDrag, moveDrag, clearDrag, isOverCart, showToast, claimAdd, releaseAdd]);

  const toastView = toast ? <View nativeID={desktop ? "salas-desktop-toast" : undefined} style={[styles.toast, desktop && styles.desktopToast, { bottom: desktop ? undefined : bottomNavHeight + insets.bottom + 12, backgroundColor: brand.primarySoft, shadowColor: brand.primaryDark }, toast.kind === 'error' && styles.toastError]}><Ionicons name={toast.kind === 'success' ? 'checkmark-circle' : 'alert-circle'} size={18} color={toast.kind === 'success' ? brand.primaryDark : '#D62828'} /><Text style={[styles.toastText, { color: brand.primaryInk }, toast.kind === 'error' && styles.toastErrorText]} accessibilityLiveRegion="polite">{toast.message}</Text></View> : null;

  return <CartFeedbackContext.Provider value={value}>
    <View ref={containerRef} style={styles.container}>
      {children}
      <View pointerEvents="none" style={styles.overlay}>
        {dragPreview ? <Animated.View style={[styles.dragPreview, { transform: dragPosition.getTranslateTransform() }]}>
          {dragPreview.imageUrl ? <Image source={{ uri: dragPreview.imageUrl }} style={styles.flightImage} resizeMode="cover" /> : <Ionicons name="cart-outline" size={23} color={brand.primaryDark} />}
        </Animated.View> : null}
        {flight ? <Animated.View style={[styles.flight, { backgroundColor: brand.primarySoft, shadowColor: brand.primaryDark, opacity, transform: [{ translateX: translate.x }, { translateY: translate.y }, { scale }] }]}>
          {flight.imageUrl && !flight.imageFailed ? <Image source={{ uri: flight.imageUrl }} style={styles.flightImage} resizeMode="cover" onError={() => setFlight(current => current ? { ...current, imageFailed: true } : null)} /> : <Ionicons name="cart-outline" size={23} color={brand.primaryDark} />}
        </Animated.View> : null}
        {!desktop && toastView}
      </View>
    </View>
    {desktop && toastView && typeof document !== 'undefined' ? createPortal(toastView, document.body) : null}
  </CartFeedbackContext.Provider>;
}

const styles = StyleSheet.create({
  container: { flex: 1, position: 'relative' },
  overlay: { ...StyleSheet.absoluteFill, zIndex: 100, elevation: 100 },
  dragPreview: { position: 'absolute', left: 0, top: 0, width: 48, height: 48, overflow: 'hidden', alignItems: 'center', justifyContent: 'center', borderWidth: 2, borderColor: '#fff', borderRadius: 24, backgroundColor: '#FFC928', shadowColor: '#003B71', shadowOpacity: .25, shadowRadius: 10, shadowOffset: { width: 0, height: 3 }, elevation: 10 },
  flight: { position: 'absolute', left: 0, top: 0, width: 42, height: 42, overflow: 'hidden', alignItems: 'center', justifyContent: 'center', borderWidth: 2, borderColor: '#fff', borderRadius: 21, shadowOpacity: .25, shadowRadius: 10, shadowOffset: { width: 0, height: 3 } },
  flightImage: { width: '100%', height: '100%' },
  toast: { position: 'absolute', left: 18, right: 18, bottom: 88, minHeight: 44, alignSelf: 'center', flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, paddingHorizontal: 14, borderRadius: 14, shadowOpacity: .16, shadowRadius: 12, shadowOffset: { width: 0, height: 3 } },
  desktopToast: { left: 'auto', right: 24, top: 140, bottom: 'auto', width: 'auto', maxWidth: 360, minWidth: 220, paddingVertical: 12, justifyContent: 'flex-start', borderWidth: 1, borderColor: '#dfe4ec' },
  toastError: { backgroundColor: '#fff1ed' },
  toastText: { fontSize: 13, fontWeight: '800' },
  toastErrorText: { color: '#D62828' },
});
