import { storefrontConfig } from '@/config';
import Ionicons from '@expo/vector-icons/Ionicons';
import { useRouter } from 'expo-router';
import { type ComponentRef, useEffect, useMemo, useRef, useState } from 'react';
import { AccessibilityInfo, ActivityIndicator, Animated, BackHandler, Platform, Pressable, ScrollView, StyleSheet, Text, TextInput, View, useWindowDimensions, type GestureResponderEvent } from 'react-native';
import { assistantConfigured, sendAssistantMessage } from '../api';
import { formatStoreMoney, storeCurrency } from '../money';
import { presentationLabel } from '../standalone-presentations';
import { cartLineKey, cartLinePrice, saleAvailability, type Product, type StorefrontCatalog } from '../types';
import { useStore } from '../store/StoreProvider';
import { useBrand } from '../brand';
import { catalogOfferProducts, isExplicitRecipeIntent, isGeneralStoreHelpIntent, isProductCatalogIntent, isPromotionsIntent, prepareAssistantCatalogQuery, searchCatalogProducts } from '../smart-search';
import { ProductImage } from './ProductImage';
import { useReducedMotion } from './useReducedMotion';
import { bottomNavHeight, motion } from '../theme';
import { useCartFeedback } from './CartFeedback';

const ASSISTANT_IDLE_MS = 45_000;
const EXPANDED_HEIGHT_DESKTOP = 780;

type AssistantMessage = {
  id: string;
  role: 'user' | 'assistant';
  text: string;
  productIds?: string[];
  showAddAll?: boolean;
  showCart?: boolean;
  showCheckout?: boolean;
  showPurchaseOptions?: boolean;
  actions?: AssistantAction[];
};

type CheckoutDraft = {
  paso: 'entrega' | 'direccion' | 'sede' | 'pago' | 'resumen' | 'confirmar';
  metodo_entrega?: 'delivery' | 'retiro';
  detalle?: string;
  pago?: string;
};

type SpeechResultEvent = { results: ArrayLike<ArrayLike<{ transcript: string }>> };
type SpeechRecognitionLike = {
  lang: string;
  interimResults: boolean;
  maxAlternatives: number;
  onstart: (() => void) | null;
  onresult: ((event: SpeechResultEvent) => void) | null;
  onerror: (() => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
};
type SpeechRecognitionConstructor = new () => SpeechRecognitionLike;

function createId() {
  return `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

function normalizeText(value: string) {
  return value.toLowerCase().normalize('NFD').replace(/\p{M}/gu, '');
}

type AssistantActionKind =
  | 'send_prompt'
  | 'add_available'
  | 'add_product'
  | 'open_picker'
  | 'show_categories'
  | 'cart'
  | 'checkout'
  | 'continue_shopping'
  | 'checkout_delivery'
  | 'checkout_pickup'
  | 'checkout_pay_movil'
  | 'checkout_pay_transfer'
  | 'checkout_pay_cash'
  | 'checkout_pay_punto'
  | 'checkout_confirm'
  | 'checkout_cancel'
  | 'clear_cart'
  | 'start_checkout'
  | 'open_offers';

type AssistantAction = {
  id: string;
  label: string;
  kind: AssistantActionKind;
  prompt?: string;
  productId?: string;
  primary?: boolean;
};

function shortProductLabel(name: string, max = 24) {
  return name.length > max ? `${name.slice(0, max - 1)}…` : name;
}

function friendlyPickupLabel(catalog: StorefrontCatalog | null, nodeId: string | null | undefined) {
  const raw = catalog?.store.nodes.find(node => node.id === nodeId)?.name
    || catalog?.store.name
    || 'esta tienda';
  return raw.replace(/^nodo\s+/i, '').trim() || 'tu tienda';
}

function welcomeActions(): AssistantAction[] {
  return [
    { id: 'cat', label: 'Buscar en el catálogo', kind: 'show_categories' },
    { id: 'rec', label: 'Ideas de recetas', kind: 'send_prompt', prompt: 'Dame ideas de recetas rápidas con productos de la tienda' },
  ];
}

function afterCatalogActions(): AssistantAction[] {
  return [
    { id: 'add-stock', label: 'Agregar al carrito', kind: 'add_available', primary: true },
    { id: 'cart', label: 'Ver carrito', kind: 'cart' },
    { id: 'pay', label: 'Pagar', kind: 'start_checkout' },
  ];
}

function afterCartAddActions(): AssistantAction[] {
  return [
    { id: 'more', label: 'Seguir buscando', kind: 'show_categories' },
    { id: 'pay', label: 'Ir a pagar', kind: 'start_checkout', primary: true },
  ];
}

function cartReviewActions(): AssistantAction[] {
  return [
    { id: 'pay', label: 'Pagar', kind: 'start_checkout', primary: true },
    { id: 'more', label: 'Seguir comprando', kind: 'show_categories' },
    { id: 'clear', label: 'Vaciar carrito', kind: 'clear_cart' },
  ];
}

function deliveryActions(): AssistantAction[] {
  return [
    { id: 'del', label: 'Delivery a domicilio', kind: 'checkout_delivery', primary: true },
    { id: 'pickup', label: 'Retiro en sede', kind: 'checkout_pickup' },
    { id: 'cancel', label: 'Cancelar', kind: 'checkout_cancel' },
  ];
}

function paymentActions(): AssistantAction[] {
  return [
    { id: 'pm', label: 'Pago móvil', kind: 'checkout_pay_movil', primary: true },
    { id: 'tr', label: 'Transferencia', kind: 'checkout_pay_transfer' },
    { id: 'ef', label: 'Efectivo', kind: 'checkout_pay_cash' },
    { id: 'pt', label: 'Punto de venta', kind: 'checkout_pay_punto' },
    { id: 'cancel', label: 'Volver', kind: 'checkout_cancel' },
  ];
}

function confirmOrderActions(): AssistantAction[] {
  return [
    { id: 'ok', label: 'Sí, ir a pagar', kind: 'checkout_confirm', primary: true },
    { id: 'cart', label: 'Revisar carrito', kind: 'cart' },
    { id: 'no', label: 'Seguir comprando', kind: 'continue_shopping' },
  ];
}

export function ShoppingAssistant({ expanded, onExpandedChange, promptRequest, dockWithProduct = false }: { expanded: boolean; onExpandedChange: (expanded: boolean) => void; promptRequest?: { id: number; prompt: string }; dockWithProduct?: boolean }) {
  const router = useRouter();
  const { width, height: windowHeight } = useWindowDimensions();
  const { catalog, selectedNode, add, cart, setQuantity, clearCart } = useStore();
  const isSalas = storefrontConfig.domain === 'salascorreia.pt';
  const storeName = catalog?.store.name?.trim();
  const assistantTitle = storeName ? `IA ${storeName}` : isSalas ? 'Assistente IA' : 'Asistente IA';
  const brand = useBrand();
  const [query, setQuery] = useState('');
  const [messages, setMessages] = useState<AssistantMessage[]>([]);
  const [conversationId, setConversationId] = useState<string>();
  const [error, setError] = useState('');
  const [sending, setSending] = useState(false);
  const [dictating, setDictating] = useState(false);
  const reducedMotion = useReducedMotion();
  const sendLock = useRef(false);
  const panelRef = useRef<ComponentRef<typeof View>>(null);
  const [lastActivity, setLastActivity] = useState(0);
  const [checkout, setCheckout] = useState<CheckoutDraft | null>(null);
  const conversationRef = useRef<ComponentRef<typeof ScrollView> | null>(null);
  const recognitionRef = useRef<SpeechRecognitionLike | null>(null);
  const lastPromptRequest = useRef(0);
  const lastProductIds = useRef<string[]>([]);
  const lastQuantities = useRef<Map<string, number>>(new Map());
  const addProductsBtnRef = useRef<ComponentRef<typeof View> | null>(null);
  const [cartPanelOpen, setCartPanelOpen] = useState(false);
  const [openPickerMessageId, setOpenPickerMessageId] = useState<string | null>(null);
  const feedback = useCartFeedback();
  const [progress] = useState(() => new Animated.Value(0));
  const expandedWidth = Math.min(400, Math.max(0, width - 20));
  const expandedHeight = dockWithProduct
    ? Math.max(240, Math.min(Math.round(windowHeight * 0.38), windowHeight - bottomNavHeight - 24))
    : Math.max(0, Math.min(EXPANDED_HEIGHT_DESKTOP, windowHeight - bottomNavHeight - 16));
  const productById = useMemo(() => new Map((catalog?.products ?? []).map(product => [product.id, product])), [catalog?.products]);
  const currency = storeCurrency(catalog);
  const cartTotal = useMemo(
    () => cart.reduce((sum, line) => sum + cartLinePrice(line) * line.quantity, 0),
    [cart],
  );

  const discovery = catalog?.store.configuration?.discovery;
  const matchPageCatalog = (normalized: string, limit = 8) => searchCatalogProducts(
    catalog?.products ?? [],
    catalog?.categories ?? [],
    normalized,
    discovery,
    limit,
  ).map(product => product.id);

  const touch = () => setLastActivity(activity => activity + 1);
  const expand = () => {
    touch();
    onExpandedChange(true);
  };

  const pushAssistant = (text: string, extras: Partial<AssistantMessage> = {}) => {
    setMessages(current => [...current, { id: createId(), role: 'assistant', text, ...extras }]);
  };

  const pushCategoryPicker = () => {
    const categories = catalog?.categories?.slice(0, 10) ?? [];
    if (!categories.length) {
      pushAssistant('Escribe el nombre del producto o usa las sugerencias de abajo.');
      return;
    }
    pushAssistant('Elige una categoría o toca «Buscar» en las sugerencias:', {
      actions: categories.map(category => ({
        id: `cat-${category.slug}`,
        label: category.name,
        kind: 'send_prompt' as const,
        prompt: `Busca productos de ${category.name}`,
      })),
    });
  };

  const promptAfterCartAdd = (added: number) => {
    pushAssistant(
      added > 0
        ? `Agregaste ${added} producto${added === 1 ? '' : 's'} al carrito.\n\n¿Deseas agregar más productos? Toca una opción:`
        : 'No había stock para agregar. ¿Quieres buscar otras opciones?',
      {
        productIds: [...lastProductIds.current],
        actions: afterCartAddActions(),
      },
    );
  };

  const finishPaymentChoice = (pago: string) => {
    const metodo = checkout?.metodo_entrega || 'delivery';
    const next: CheckoutDraft = { ...checkout, paso: 'resumen', pago, metodo_entrega: metodo };
    setCheckout(next);
    pushAssistant(
      `Resumen:\n${cartSummaryText()}\nEntrega: ${metodo === 'retiro' ? 'Retiro en sede' : 'Delivery'}\nPago: ${pago.replace('_', ' ')}\n\n¿Confirmas?`,
      { actions: confirmOrderActions(), showCart: true },
    );
  };

  const runAssistantAction = (action: AssistantAction, message: AssistantMessage) => {
    touch();
    switch (action.kind) {
      case 'send_prompt':
        if (action.prompt) void send(action.prompt);
        return;
      case 'add_available': {
        const ids = message.productIds?.length ? message.productIds : lastProductIds.current;
        const added = addAvailableFromIds(ids);
        if (added) promptAfterCartAdd(added);
        return;
      }
      case 'add_product': {
        if (!action.productId) return;
        const product = productById.get(action.productId);
        if (!product || saleAvailability(product) <= 0) {
          feedback.showToast('Producto agotado.', 'error');
          return;
        }
        add(product, 1);
        pulseCartFromAssistant();
        feedback.showToast('Agregado al carrito');
        setCartPanelOpen(true);
        promptAfterCartAdd(1);
        return;
      }
      case 'open_picker':
        setOpenPickerMessageId(message.id);
        return;
      case 'show_categories':
        pushCategoryPicker();
        return;
      case 'cart':
        setCartPanelOpen(true);
        pushAssistant(cartSummaryText(), { actions: cartReviewActions(), showCart: true });
        return;
      case 'checkout':
        if (!cart.length) {
          pushAssistant('Tu carrito está vacío. Busca productos con los botones:', { actions: afterCatalogActions() });
          pushCategoryPicker();
          return;
        }
        onExpandedChange(false);
        router.push('/checkout');
        return;
      case 'continue_shopping':
        onExpandedChange(false);
        return;
      case 'open_offers':
        onExpandedChange(false);
        router.push('/offers');
        return;
      case 'start_checkout':
        if (!cart.length) {
          pushAssistant('Agrega productos antes de comprar.', { actions: afterCatalogActions() });
          return;
        }
        setCheckout({ paso: 'entrega' });
        pushAssistant('¿Cómo quieres recibir tu pedido?', { actions: deliveryActions() });
        return;
      case 'checkout_delivery':
        setCheckout({ paso: 'pago', metodo_entrega: 'delivery' });
        pushAssistant('Elige el método de pago:', { actions: paymentActions() });
        return;
      case 'checkout_pickup':
        setCheckout({ paso: 'pago', metodo_entrega: 'retiro' });
        pushAssistant('Elige el método de pago:', { actions: paymentActions() });
        return;
      case 'checkout_pay_movil':
        finishPaymentChoice('pago_movil');
        return;
      case 'checkout_pay_transfer':
        finishPaymentChoice('transferencia');
        return;
      case 'checkout_pay_cash':
        finishPaymentChoice('efectivo');
        return;
      case 'checkout_pay_punto':
        finishPaymentChoice('punto');
        return;
      case 'checkout_confirm':
        setCheckout(null);
        onExpandedChange(false);
        router.push('/checkout');
        return;
      case 'checkout_cancel':
        setCheckout(null);
        pushAssistant('Compra en pausa. Tu carrito sigue igual:', { actions: cartReviewActions(), showCart: true });
        return;
      case 'clear_cart':
        clearCart();
        setCheckout(null);
        pushAssistant('Carrito vacío. ¿Buscamos productos?', { actions: afterCatalogActions() });
        pushCategoryPicker();
        return;
      default:
        return;
    }
  };

  const cartSummaryText = () => {
    if (!cart.length) return 'Tu carrito está vacío. Busca un producto o arma una receta para llenarlo.';
    const lines = cart.slice(0, 8).map(line => `• ${line.product.name} x${line.quantity} — ${formatStoreMoney(cartLinePrice(line) * line.quantity, currency)}`);
    return `Tu carrito (${cart.length} ítem${cart.length === 1 ? '' : 's'}):\n${lines.join('\n')}\nTotal: ${formatStoreMoney(cartTotal, currency)}\nPuedes decir “quita X”, “pon 2 de Y” o “quiero pagar”.`;
  };

  const pulseCartFromAssistant = () => {
    addProductsBtnRef.current?.measureInWindow((x, y, w, h) => {
      feedback.animateToCart({ x, y, width: w, height: h });
    });
  };

  const addProductsById = (ids: string[], quantities?: Map<string, number>) => {
    let added = 0;
    ids.forEach(id => {
      const product = productById.get(id);
      if (!product || saleAvailability(product) <= 0) return;
      add(product, quantities?.get(id) || 1);
      added += 1;
    });
    return added;
  };

  const addAvailableFromIds = (ids: string[]) => {
    const availableIds = ids.filter(id => {
      const product = productById.get(id);
      return product && saleAvailability(product) > 0;
    });
    const added = addProductsById(availableIds);
    if (added) {
      pulseCartFromAssistant();
      feedback.showToast(`Agregado${added === 1 ? '' : 's'} al carrito (${added})`);
      setCartPanelOpen(true);
    } else {
      feedback.showToast('Ninguno de estos productos tiene stock ahora. Abre la ficha para ver detalles.', 'error');
    }
    return added;
  };

  const openProductPage = (productId: string) => {
    touch();
    onExpandedChange(true);
    router.push({ pathname: '/product/[id]', params: { id: productId } });
  };

  const handleLocalCartCommand = (normalized: string): boolean => {
    const q = normalizeText(normalized);

    if (/(agregar todo|anade todo|añade todo|mete todo|agrega todo)/.test(q)) {
      const added = addProductsById(lastProductIds.current, lastQuantities.current);
      if (added) promptAfterCartAdd(added);
      else pushAssistant('No pude agregar esos productos. Revisa disponibilidad o elige con los botones.', { actions: afterCatalogActions() });
      return true;
    }

    if (/(ver carrito|mi carrito|mostrar carrito|que llevo)/.test(q)) {
      pushAssistant(cartSummaryText(), { showCart: true, actions: cartReviewActions() });
      return true;
    }

    if (/(vaciar carrito|limpiar carrito|borra el carrito)/.test(q)) {
      clearCart();
      setCheckout(null);
      pushAssistant('Listo, vacié el carrito.');
      return true;
    }

    if (/quita|saca|elimina|remover/.test(q) && /carrito|producto|uno|ultimo|último/.test(q)) {
      const line = cart[cart.length - 1];
      if (!line) {
        pushAssistant('Tu carrito está vacío.');
        return true;
      }
      const nextQty = line.quantity > 1 ? line.quantity - 1 : 0;
      setQuantity(cartLineKey(line), nextQty);
      pushAssistant(
        nextQty < 1 ? `Quité ${line.product.name} del carrito.` : `Dejé ${line.product.name} en ${nextQty}.`,
        { actions: cartReviewActions() },
      );
      setCartPanelOpen(true);
      return true;
    }

    const removeMatch = q.match(/(?:quita|sacar|saca|elimina|remover)\s+(.+)/);
    if (removeMatch) {
      const needle = removeMatch[1].trim().replace(/(del carrito|en el carrito)$/i, '').trim();
      const line = cart.find(item => normalizeText(item.product.name).includes(needle) || normalizeText(item.product.brand_ref || '').includes(needle));
      if (!line) {
        pushAssistant('No encontré ese producto en tu carrito.');
        return true;
      }
      setQuantity(cartLineKey(line), 0);
      pushAssistant(`Quité ${line.product.name} del carrito.`, { actions: cartReviewActions() });
      setCartPanelOpen(true);
      return true;
    }

    const qtyMatch = q.match(/(?:pon|deja|cambia|sube|baja)\s+(\d+)\s+(?:de\s+)?(.+)/) || q.match(/(\d+)\s+(?:de|unidades? de)\s+(.+)/);
    if (qtyMatch) {
      const quantity = Number(qtyMatch[1]);
      const needle = qtyMatch[2].trim();
      const line = cart.find(item => normalizeText(item.product.name).includes(needle) || normalizeText(item.product.brand_ref || '').includes(needle));
      if (!line || !Number.isFinite(quantity)) {
        pushAssistant('No encontré ese producto en tu carrito para cambiar la cantidad.');
        return true;
      }
      setQuantity(cartLineKey(line), Math.max(0, quantity));
      pushAssistant(quantity < 1
        ? `Quité ${line.product.name}.`
        : `Dejé ${line.product.name} en ${quantity}.`, { showCart: true });
      return true;
    }

    if (checkout) {
      if (checkout.paso === 'entrega') {
        if (/delivery|domicilio|envio|envío/.test(q)) {
          setCheckout({ paso: 'pago', metodo_entrega: 'delivery' });
          pushAssistant('Elige el método de pago:', { actions: paymentActions() });
          return true;
        }
        if (/retiro|sede|pickup|nodo/.test(q)) {
          setCheckout({ paso: 'pago', metodo_entrega: 'retiro' });
          pushAssistant('Elige el método de pago:', { actions: paymentActions() });
          return true;
        }
      }
      if (checkout.paso === 'pago') {
        let pago = 'pago_movil';
        if (/transfer/.test(q)) pago = 'transferencia';
        else if (/efectivo/.test(q)) pago = 'efectivo';
        else if (/punto/.test(q)) pago = 'punto';
        else if (/zelle/.test(q)) pago = 'zelle';
        else if (!/movil|móvil|pago movil|pago móvil/.test(q)) {
          pushAssistant('Elige el método de pago:', { actions: paymentActions() });
          return true;
        }
        finishPaymentChoice(pago);
        return true;
      }
      if (checkout.paso === 'resumen' || checkout.paso === 'confirmar') {
        if (/si|sí|confirmo|confirma|dale|ok|acepto/.test(q)) {
          setCheckout(null);
          router.push('/checkout');
          return true;
        }
        if (/no|cancel|despues|después/.test(q)) {
          setCheckout(null);
          pushAssistant('Compra en pausa:', { actions: cartReviewActions() });
          return true;
        }
      }
    }

    if (/(quiero pagar|quiero comprar|hacer pedido|finalizar compra|pagar ahora|checkout)/.test(q)) {
      if (!cart.length) {
        pushAssistant('Tu carrito está vacío. Busca productos con los botones:', { actions: afterCatalogActions() });
        pushCategoryPicker();
        return true;
      }
      setCheckout({ paso: 'entrega' });
      pushAssistant('¿Cómo quieres recibir tu pedido?', { actions: deliveryActions(), showCart: true });
      return true;
    }

    return false;
  };

  useEffect(() => {
    const animation = Animated.timing(progress, {
      toValue: expanded ? 1 : 0,
      duration: reducedMotion ? 0 : expanded ? motion.assistantOpen : motion.assistantClose,
      useNativeDriver: Platform.OS !== 'web',
    });
    animation.start();
    return () => animation.stop();
  }, [expanded, progress, reducedMotion]);

  useEffect(() => {
    if (Platform.OS !== 'web') return;
    const panel = panelRef.current as unknown as HTMLElement | null;
    if (panel) panel.inert = !expanded;
  }, [expanded]);

  useEffect(() => {
    if (!expanded) return;
    const close = () => { recognitionRef.current?.stop(); onExpandedChange(false); };
    const subscription = BackHandler.addEventListener('hardwareBackPress', () => { close(); return true; });
    if (Platform.OS !== 'web') return () => subscription.remove();
    const panel = panelRef.current as unknown as HTMLElement | null;
    const frame = requestAnimationFrame(() => panel?.querySelector<HTMLElement>('#storefront-assistant-close')?.focus({ preventScroll: true }));
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return;
      event.preventDefault();
      event.stopPropagation();
      close();
    };
    document.addEventListener('keydown', onKeyDown);
    return () => {
      cancelAnimationFrame(frame);
      subscription.remove();
      document.removeEventListener('keydown', onKeyDown);
      recognitionRef.current?.stop();
      document.getElementById('storefront-ai-toggle')?.focus({ preventScroll: true });
    };
  }, [expanded, onExpandedChange]);

  useEffect(() => {
    if (!expanded || query.trim() || sending || dictating || checkout) return;
    const timeout = setTimeout(() => onExpandedChange(false), ASSISTANT_IDLE_MS);
    return () => clearTimeout(timeout);
  }, [checkout, dictating, expanded, lastActivity, onExpandedChange, query, sending]);

  useEffect(() => {
    if (!promptRequest || promptRequest.id === lastPromptRequest.current) return;
    lastPromptRequest.current = promptRequest.id;
    setQuery(promptRequest.prompt);
    setError('');
    setLastActivity(activity => activity + 1);
    onExpandedChange(true);
  }, [onExpandedChange, promptRequest]);

  useEffect(() => () => {
    recognitionRef.current?.stop();
    recognitionRef.current = null;
  }, []);

  useEffect(() => {
    if (expanded && messages.length) {
      requestAnimationFrame(() => conversationRef.current?.scrollToEnd({ animated: !reducedMotion }));
    }
  }, [expanded, messages, reducedMotion]);

  const processSend = async (value: string) => {
    const normalized = value.trim();
    if (!normalized || sending) return;
    expand();
    setQuery('');
    setError('');
    setMessages(current => [...current, { id: createId(), role: 'user', text: normalized }]);

    if (handleLocalCartCommand(normalized)) {
      touch();
      return;
    }

    const wantsCatalogProducts = isProductCatalogIntent(normalized);
    const skipLocalCatalog = isGeneralStoreHelpIntent(normalized);
    const pickupLabel = friendlyPickupLabel(catalog, selectedNode);

    const respondPromotions = () => {
      const offers = catalogOfferProducts(catalog?.products ?? []);
      const stocked = offers.filter(product => saleAvailability(product) > 0);
      const showcase = (stocked.length ? stocked : offers).slice(0, 8);
      lastProductIds.current = showcase.map(product => product.id);
      lastQuantities.current = new Map();
      if (!offers.length) {
        setMessages(current => [...current, {
          id: createId(),
          role: 'assistant',
          text: `Por ahora no hay promociones activas en ${pickupLabel}. Cuando la tienda publique ofertas, las verás en la sección «Ofertas» del menú.\n\nSi buscas algo concreto, dime el producto o elige una categoría.`,
          actions: [
            { id: 'cat', label: 'Buscar productos', kind: 'show_categories' },
            { id: 'rec', label: 'Ideas de recetas', kind: 'send_prompt', prompt: 'Dame ideas de recetas rápidas' },
          ],
        }]);
        touch();
        return;
      }
      const count = offers.length;
      const stockNote = stocked.length < offers.length
        ? '\n\nAlgunas ofertas pueden estar agotadas en tu zona; las que tienen stock las puedes agregar desde aquí.'
        : '';
      setMessages(current => [...current, {
        id: createId(),
        role: 'assistant',
        text: `Sí, hay ${count} ${count === 1 ? 'producto en promoción' : 'productos en promoción'} para ${pickupLabel}. El precio que ves ya incluye el descuento.${stockNote}\n\nTe muestro algunas; también puedes abrir la sección Ofertas.`,
        productIds: showcase.map(product => product.id),
        actions: [
          { id: 'offers', label: 'Ver todas las ofertas', kind: 'open_offers', primary: true },
          { id: 'cat', label: 'Seguir buscando', kind: 'show_categories' },
        ],
      }]);
      touch();
    };

    if (isPromotionsIntent(normalized) && catalog?.products?.length) {
      respondPromotions();
      return;
    }

    const localCatalogHits = () => searchCatalogProducts(
      catalog?.products ?? [],
      catalog?.categories ?? [],
      normalized,
      discovery,
      8,
    );

    const respondNoCatalog = (rawQuery: string) => {
      const term = prepareAssistantCatalogQuery(rawQuery) || rawQuery.trim();
      lastProductIds.current = [];
      lastQuantities.current = new Map();
      setMessages(current => [...current, {
        id: createId(),
        role: 'assistant',
        text: `No encontré «${term}» en el catálogo de ${pickupLabel}.\n\nPrueba otra palabra, elige una categoría o, si lo que buscas es otra cosa (ofertas, pago o entrega), pregúntame directamente.`,
        actions: [
          { id: 'more', label: 'Ver categorías', kind: 'show_categories' },
          { id: 'promo', label: '¿Hay promociones?', kind: 'send_prompt', prompt: '¿Tienen promociones?' },
          { id: 'rec', label: 'Ideas de recetas', kind: 'send_prompt', prompt: 'Dame ideas de recetas rápidas' },
        ],
      }]);
      touch();
    };

    const respondWithCatalog = (productIds: string[], prefix: string) => {
      if (!productIds.length) {
        respondNoCatalog(normalized);
        return;
      }
      lastProductIds.current = productIds;
      lastQuantities.current = new Map();
      const anyStock = productIds.some(id => {
        const product = productById.get(id);
        return product && saleAvailability(product) > 0;
      });
      const stockNote = productIds.length && !anyStock
        ? '\n\nEstán agotados ahora; el botón + está desactivado hasta que haya stock.'
        : '';
      const stockOf = (id: string) => {
        const product = productById.get(id);
        return product ? saleAvailability(product) : 0;
      };
      const sortedIds = [...productIds].sort((left, right) => stockOf(right) - stockOf(left));
      setMessages(current => [...current, {
        id: createId(),
        role: 'assistant',
        text: `${prefix}${stockNote}\n\nToca la tarjeta para ver el producto como en el catálogo, usa + para agregar o quitar, o elige una acción:`,
        productIds: sortedIds,
        actions: afterCatalogActions(),
      }]);
      touch();
    };

    if (!isExplicitRecipeIntent(normalized) && catalog?.products?.length && !skipLocalCatalog) {
      const localHits = localCatalogHits();
      if (localHits.length) {
        respondWithCatalog(
          localHits.map(product => product.id),
          'Estas opciones salen del catálogo de la tienda:',
        );
        return;
      }
      if (wantsCatalogProducts) {
        respondNoCatalog(normalized);
        return;
      }
    }

    if (!assistantConfigured) {
      const matches = searchCatalogProducts(
        catalog?.products ?? [],
        catalog?.categories ?? [],
        normalized,
        discovery,
        8,
      );
      lastProductIds.current = matches.map(product => product.id);
      lastQuantities.current = new Map();
      setMessages(current => [...current, {
        id: createId(),
        role: 'assistant',
        text: matches.length
          ? 'El asistente conversacional no está disponible ahora. Estos productos del catálogo coinciden con tu búsqueda:'
          : `No hay «${prepareAssistantCatalogQuery(normalized)}» en el catálogo de esta tienda ahora mismo.`,
        productIds: matches.map(product => product.id),
        actions: matches.length ? afterCatalogActions() : [
          { id: 'more', label: 'Buscar otra categoría', kind: 'show_categories' },
          { id: 'shop', label: 'Seguir en la tienda', kind: 'continue_shopping' },
        ],
      }]);
      touch();
      return;
    }

    if (wantsCatalogProducts) {
      respondNoCatalog(normalized);
      return;
    }

    const catalogFallbackIds = matchPageCatalog(normalized);
    setSending(true);
    try {
      const result = await sendAssistantMessage(normalized, conversationId, selectedNode || undefined);
      setConversationId(result.conversation_id);

      if (result.accion === 'ver_carrito') {
        pushAssistant(cartSummaryText(), { showCart: true, actions: cartReviewActions() });
        touch();
        return;
      }
      if (result.accion === 'checkout' || result.compra?.paso) {
        const paso = (result.compra?.paso || 'entrega') as CheckoutDraft['paso'];
        setCheckout({
          paso: paso === 'confirmar' ? 'resumen' : paso,
          metodo_entrega: result.compra?.metodo_entrega === 'retiro' ? 'retiro' : result.compra?.metodo_entrega === 'delivery' ? 'delivery' : checkout?.metodo_entrega,
          pago: result.compra?.pago || checkout?.pago,
          detalle: checkout?.detalle,
        });
        if (paso === 'resumen' || paso === 'confirmar') {
          pushAssistant(
            `${result.message}\n\n${cartSummaryText()}\nEntrega: ${result.compra?.metodo_entrega || checkout?.metodo_entrega || 'por definir'}\nPago: ${(result.compra?.pago || checkout?.pago || 'por definir').replace('_', ' ')}\n¿Confirmas el pedido?`,
            { showCart: true, actions: confirmOrderActions() },
          );
          touch();
          return;
        }
      }

      if (wantsCatalogProducts || (!isExplicitRecipeIntent(normalized) && (result.mercado?.length || result.receta_total != null))) {
        const catalogIds = matchPageCatalog(normalized);
        if (catalogIds.length) {
          respondWithCatalog(catalogIds, 'Estas opciones salen del catálogo de la tienda:');
          return;
        }
        if (wantsCatalogProducts) {
          respondNoCatalog(normalized);
          return;
        }
      }

      const fromAgent = (result.product_ids ?? []).filter(id => productById.has(id));
      const quantities = new Map<string, number>();
      const fromMercado = (result.mercado ?? []).flatMap(item => {
        if (item.product_id && productById.has(item.product_id)) {
          quantities.set(item.product_id, item.quantity || 1);
          return [item.product_id];
        }
        const needle = item.producto.toLowerCase().normalize('NFD').replace(/\p{M}/gu, '');
        const hit = (catalog?.products ?? []).find(product => {
          const name = product.name.toLowerCase().normalize('NFD').replace(/\p{M}/gu, '');
          return name.includes(needle) || needle.split(/\s+/).filter(part => part.length > 3).every(part => name.includes(part));
        });
        if (hit) quantities.set(hit.id, item.quantity || 1);
        return hit ? [hit.id] : [];
      });
      const fromPageCatalog = matchPageCatalog(normalized);
      const productIds = [...new Set([
        ...fromAgent,
        ...fromMercado,
        ...fromPageCatalog,
      ])];
      lastProductIds.current = productIds;
      lastQuantities.current = quantities;
      let replyText = result.message;
      if (fromPageCatalog.length && !fromAgent.length && !fromMercado.length) {
        replyText = 'Estos productos salen del mismo catálogo que ves en la tienda:';
      } else if (fromPageCatalog.length && (fromAgent.length || fromMercado.length)) {
        const extras = fromPageCatalog.filter(id => !fromAgent.includes(id) && !fromMercado.includes(id));
        if (extras.length) replyText = `${result.message}\n\nTambién encontré estas opciones del catálogo:`;
      }
      setMessages(current => [...current, {
        id: createId(),
        role: 'assistant',
        text: replyText,
        productIds,
        showCheckout: result.accion === 'checkout',
        actions: productIds.length ? afterCatalogActions() : (cart.length ? cartReviewActions() : undefined),
      }]);
      touch();
    } catch {
      // Preserve the failed input for explicit retry and the current catalog fallback.
      setQuery(normalized);
      const fallbackIds = catalogFallbackIds.length ? catalogFallbackIds : matchPageCatalog(normalized);
      lastProductIds.current = fallbackIds;
      lastQuantities.current = new Map();
      if (fallbackIds.length) {
        setMessages(current => [...current, {
          id: createId(),
          role: 'assistant',
          text: 'El asistente tardó en responder, pero estos productos del catálogo de la tienda coinciden con tu búsqueda:',
          productIds: fallbackIds,
          actions: fallbackIds.length ? afterCatalogActions() : undefined,
        }]);
      } else if (isProductCatalogIntent(normalized)) {
        respondNoCatalog(normalized);
      } else {
        setError('No pude conectar con el asistente. Inténtalo de nuevo o usa el buscador de productos.');
      }
      touch();
    } finally {
      setSending(false);
    }
  };

  const send = async (value = query) => {
    if (sendLock.current || !value.trim()) return;
    sendLock.current = true;
    try { await processSend(value); }
    finally { sendLock.current = false; }
  };

  const startVoice = () => {
    expand();
    if (recognitionRef.current) {
      recognitionRef.current.stop();
      return;
    }
    const speechWindow = typeof window === 'undefined' ? undefined : window as Window & {
      SpeechRecognition?: SpeechRecognitionConstructor;
      webkitSpeechRecognition?: SpeechRecognitionConstructor;
    };
    const SpeechRecognition = speechWindow?.SpeechRecognition ?? speechWindow?.webkitSpeechRecognition;
    if (!SpeechRecognition) {
      setError('El dictado no está disponible en este navegador. Puedes escribir tu consulta.');
      return;
    }

    try {
      const recognition = new SpeechRecognition();
      recognition.lang = isSalas ? 'pt-PT' : 'es';
      recognition.onstart = () => { setDictating(true); touch(); };
      recognition.interimResults = false;
      recognition.maxAlternatives = 1;
      recognition.onresult = event => {
        const transcript = event.results[0]?.[0]?.transcript?.trim();
        if (transcript) setQuery(transcript);
        touch();
      };
      recognition.onerror = () => {
        setDictating(false);
        setError('No se pudo iniciar el dictado. Revisa el permiso del micrófono o escribe tu consulta.');
        touch();
      };
      recognition.onend = () => {
        if (recognitionRef.current === recognition) recognitionRef.current = null;
        setDictating(false);
        touch();
      };
      recognitionRef.current = recognition;
      setError('');
      recognition.start();
      touch();
    } catch {
      recognitionRef.current = null;
      setDictating(false);
      setError('No se pudo iniciar el dictado. Puedes escribir tu consulta.');
    }
  };

  const minimize = () => {
    touch();
    if (dictating) recognitionRef.current?.stop();
    onExpandedChange(false);
  };

  const suggestions = [
    ...(assistantConfigured ? [
      { label: isSalas ? 'Buscar produtos' : 'Buscar harina', prompt: isSalas ? 'Busca produtos no catálogo' : 'Busca harina de maíz' },
      { label: isSalas ? 'Receitas' : 'Receta rápida', prompt: isSalas ? 'Sugere uma receita rápida' : 'Dame una receta rápida' },
      { label: isSalas ? 'Carrinho' : 'Mi carrito', prompt: 'Ver carrito' },
    ] : []),
  ];

  return <Animated.View ref={panelRef} pointerEvents={expanded ? 'auto' : 'none'} accessibilityElementsHidden={!expanded} importantForAccessibility={expanded ? 'auto' : 'no-hide-descendants'} style={[styles.root, styles.rootOpen, { width: expandedWidth, height: expandedHeight, borderColor: brand.primarySoft, shadowColor: brand.primaryDark, opacity: progress, transform: [{ translateY: progress.interpolate({ inputRange: [0, 1], outputRange: [reducedMotion ? 0 : 24, 0] }) }] }]} accessibilityLabel={assistantTitle}>
    <View style={styles.topRow}>
      <Pressable style={styles.heading} onPress={expand} accessibilityRole="button" accessibilityLabel={expanded ? 'Asistente expandido' : 'Expandir asistente'} accessibilityState={{ expanded }}>
        <View style={[styles.icon, { backgroundColor: '#FFC928' }]}><Ionicons name="sparkles" size={19} color="#003B71" /></View>
        <View style={styles.headingCopy}>
          <Text style={[styles.title, { color: brand.primaryDark }]}>{assistantTitle}</Text>
          <Text style={styles.cartHint}>{isSalas ? 'O teu assistente de compras' : 'Tu asistente de compras'}</Text>
          {cart.length ? <Text accessibilityLiveRegion="polite" style={styles.cartHint}>{cart.length} {isSalas ? 'no carrinho' : 'en carrito'} · {formatStoreMoney(cartTotal, currency)}</Text> : null}
        </View>
      </Pressable>
      <Pressable nativeID="storefront-assistant-close" style={[styles.minimize, { backgroundColor: brand.primarySoft }]} onPress={minimize} accessibilityRole="button" accessibilityLabel={isSalas ? 'Minimizar assistente IA' : 'Minimizar asistente IA'}>
        <Ionicons name="chevron-down" size={19} color={brand.primaryDark} />
      </Pressable>
    </View>

    <View style={styles.expandedBody}>
      <ScrollView
        ref={conversationRef}
        style={styles.conversation}
        contentContainerStyle={styles.conversationContent}
        keyboardShouldPersistTaps="handled"
        onScrollBeginDrag={touch}
        onContentSizeChange={() => { if (expanded) conversationRef.current?.scrollToEnd({ animated: !reducedMotion }); }}
      >
        {!messages.length ? <View style={styles.welcome}>
          <View style={styles.welcomeIcon}><Ionicons name="sparkles-outline" size={30} color={brand.primaryDark} /></View>
          <Text accessibilityRole="header" style={[styles.welcomeTitle, { color: brand.primaryDark }]}>{isSalas ? 'Como posso ajudar?' : '¿Cómo puedo ayudarte?'}</Text>
          <Text style={styles.emptyPrompt}>{isSalas
            ? assistantConfigured ? 'Escreve ou escolhe uma opção. Procuro no catálogo, sugiro receitas e ajudo-te a pagar.' : 'O assistente está indisponível. Podes procurar produtos no catálogo.'
            : assistantConfigured ? 'Escribe o elige una opción. Busco en el catálogo, armo recetas y te ayudo a pagar desde aquí.' : 'El asistente no está conectado. Aun así puedes buscar productos en el catálogo.'}</Text>
          <AssistantActionButtons actions={welcomeActions()} brand={brand} onPress={action => runAssistantAction(action, { id: 'welcome', role: 'assistant', text: '' })} />
        </View> : null}
        {messages.map(message => <View key={message.id} style={[styles.message, message.role === 'user' ? styles.userMessage : styles.assistantMessage, message.role === 'user' && { backgroundColor: brand.primary }]}>
          <Text style={[styles.messageText, message.role === 'user' && { color: brand.onPrimary }]}>{message.text}</Text>
          {message.productIds?.map(id => {
            const product = productById.get(id);
            return product ? <AssistantProduct key={`${message.id}:${id}`} product={product} onOpen={() => openProductPage(id)} onAdded={() => { pulseCartFromAssistant(); setCartPanelOpen(true); promptAfterCartAdd(1); }} /> : null;
          })}
          {openPickerMessageId === message.id && message.productIds?.length ? <View style={styles.pickerRow}>
            <Text style={styles.pickerHint}>Toca para agregar al carrito:</Text>
            {message.productIds.map(id => {
              const product = productById.get(id);
              if (!product) return null;
              const available = saleAvailability(product) > 0;
              return <Pressable
                key={`pick-${message.id}-${id}`}
                style={[styles.pickerChip, { borderColor: brand.primary, opacity: available ? 1 : 0.55 }]}
                onPress={() => runAssistantAction({ id: `ap-${id}`, label: product.name, kind: 'add_product', productId: id }, message)}
                accessibilityRole="button"
                accessibilityLabel={available ? `Agregar ${product.name}` : `${product.name} agotado`}
              >
                <Text style={[styles.pickerChipText, { color: brand.primaryDark }]}>{available ? `+ ${shortProductLabel(product.name)}` : `${shortProductLabel(product.name)} (agotado)`}</Text>
              </Pressable>;
            })}
          </View> : null}
          {message.actions?.length ? <AssistantActionButtons actions={message.actions} brand={brand} onPress={action => runAssistantAction(action, message)} /> : null}
          {message.showCheckout ? <AssistantActionButtons actions={deliveryActions()} brand={brand} onPress={action => runAssistantAction(action, message)} /> : null}
        </View>)}
        {sending ? <View style={[styles.message, styles.assistantMessage, styles.processing]}><ActivityIndicator size="small" color={brand.primaryDark} /><Text style={styles.pending} accessibilityLiveRegion="polite">{isSalas ? 'A preparar uma resposta…' : 'Estoy preparando una respuesta…'}</Text></View> : null}
        {dictating ? <Text style={styles.listening} accessibilityLiveRegion="polite">{isSalas ? 'A ouvir… Podes falar.' : 'Escuchando… Habla ahora.'}</Text> : null}
        {error ? <View style={[styles.message, styles.errorMessage]}><Text style={styles.errorText} accessibilityRole="alert">{error}</Text></View> : null}
        {suggestions.length ? <View style={styles.suggestions}>
          {suggestions.map(item => <Pressable key={item.label} style={[styles.suggestion, sending && styles.sendDisabled]} disabled={sending} accessibilityState={{ disabled: sending }} onPress={() => { touch(); void send(item.prompt); }} accessibilityRole="button">
            <Text style={[styles.suggestionText, { color: brand.primaryDark }]}>{item.label}</Text>
          </Pressable>)}
        </View> : null}
      </ScrollView>
    </View>

    {expanded ? <View style={styles.cartActions}>
      <View ref={addProductsBtnRef} collapsable={false} />
      <Pressable style={[styles.cartActionBtn, cartPanelOpen && styles.cartActionBtnActive]} onPress={() => { touch(); if (!cart.length) { pushAssistant(cartSummaryText(), { actions: cartReviewActions() }); return; } setCartPanelOpen(open => !open); }} accessibilityRole="button" accessibilityLabel={cart.length ? `Carrito, ${cart.length} productos` : 'Carrito vacío'}>
        <Ionicons name="cart-outline" size={15} color={brand.primaryDark} />
        <Text style={[styles.cartActionText, { color: brand.primaryDark }]}>Carrito{cart.length ? ` (${cart.length})` : ''}</Text>
      </Pressable>
      <Pressable style={[styles.cartActionBtn, styles.cartActionBuy, cart.length ? { backgroundColor: brand.primary, borderColor: brand.primary } : null]} disabled={!cart.length} onPress={() => { touch(); setCheckout({ paso: 'entrega' }); pushAssistant('¿Cómo quieres recibir tu pedido?', { actions: deliveryActions() }); }} accessibilityRole="button" accessibilityLabel="Pagar con el asistente">
        <Text style={[styles.cartActionBuyText, { color: cart.length ? brand.onPrimary : brand.primaryDark }]}>Pagar</Text>
      </Pressable>
    </View> : null}

    {expanded && cartPanelOpen && cart.length ? <View style={styles.cartPanel}>
      {cart.map(line => {
        const key = cartLineKey(line);
        const lineTotal = cartLinePrice(line) * line.quantity;
        return <View key={key} style={styles.cartPanelLine}>
          <Text style={styles.cartPanelName} numberOfLines={1}>{line.product.name}</Text>
          <View style={styles.cartPanelQty}>
            <Pressable
              style={[styles.cartPanelQtyBtn, line.quantity <= 1 && styles.disabled]}
              disabled={line.quantity <= 1}
              onPress={() => { if (line.quantity > 1) { setQuantity(key, line.quantity - 1); touch(); } }}
              accessibilityRole="button"
              accessibilityLabel={`Quitar una unidad de ${line.product.name}`}
            >
              <Ionicons name="remove" size={14} color={brand.primaryDark} />
            </Pressable>
            <Text style={styles.cartPanelQtyVal}>{line.quantity}</Text>
            <Pressable style={styles.cartPanelQtyBtn} disabled={saleAvailability(line.product, line.variant) <= line.quantity} onPress={() => { if (saleAvailability(line.product, line.variant) > line.quantity) add(line.product, 1, line.variant); touch(); }} accessibilityRole="button" accessibilityLabel={`Agregar ${line.product.name}`}>
              <Ionicons name="add" size={14} color={brand.primaryDark} />
            </Pressable>
          </View>
          <Pressable style={styles.cartPanelTrash} onPress={() => { setQuantity(key, 0); touch(); }} accessibilityRole="button" accessibilityLabel={`Eliminar ${line.product.name} del carrito`}>
            <Ionicons name="trash-outline" size={15} color="#9a4d42" />
          </Pressable>
          <Text style={styles.cartPanelPrice}>{formatStoreMoney(lineTotal, currency)}</Text>
        </View>;
      })}
      <View style={styles.cartPanelFooter}>
        <Text style={styles.cartPanelTotal}>Total {formatStoreMoney(cartTotal, currency)}</Text>
        <Pressable onPress={() => { touch(); onExpandedChange(false); router.push('/cart'); }} accessibilityRole="button">
          <Text style={[styles.cartPanelLink, { color: brand.primaryDark }]}>Ver carrito completo</Text>
        </Pressable>
      </View>
    </View> : null}

    <View style={styles.composer}>
      <TextInput
        value={query}
        onFocus={expand}
        onChangeText={value => { setQuery(value); expand(); }}
        onSubmitEditing={() => void send()}
        editable={expanded && !sending}
        placeholder={isSalas ? 'Receitas, produtos ou compras…' : 'Recetas, productos o compra…'}
        placeholderTextColor="#6B7280"
        style={styles.input}
        returnKeyType="send"
        accessibilityLabel={isSalas ? 'Escreve produtos, receitas ou perguntas sobre compras' : 'Escribe productos, recetas o consultas de compra'}
      />
      <Pressable style={[styles.voice, dictating && { backgroundColor: '#FFC928' }]} onPress={startVoice} accessibilityRole="button" accessibilityLabel={dictating ? (isSalas ? 'Parar ditado' : 'Detener dictado') : (isSalas ? 'Ditar mensagem' : 'Grabar voz')} accessibilityState={{ selected: dictating }}>
        <Ionicons name={dictating ? 'mic' : 'mic-outline'} size={19} color={brand.primaryDark} />
      </Pressable>
      <Pressable style={[styles.send, { backgroundColor: query.trim() && !sending ? '#FFC928' : '#E5E7EB' }]} disabled={!query.trim() || sending} onPress={() => void send()} accessibilityRole="button" accessibilityLabel={isSalas ? 'Enviar mensagem ao assistente' : 'Enviar mensaje al asistente'} accessibilityState={{ disabled: !query.trim() || sending, busy: sending }}>
        {sending ? <ActivityIndicator size="small" color={brand.primaryDark} /> : <Ionicons name="arrow-up" size={18} color={query.trim() ? '#003B71' : '#6B7280'} />}
      </Pressable>
    </View>
  </Animated.View>;
}

function AssistantActionButtons({ actions, brand, onPress }: { actions: AssistantAction[]; brand: ReturnType<typeof useBrand>; onPress: (action: AssistantAction) => void }) {
  return <View style={styles.actionRow}>
    {actions.map(action => <Pressable
      key={action.id}
      style={[
        styles.actionChip,
        { borderColor: brand.primary },
        action.primary ? { backgroundColor: brand.primary, borderColor: brand.primary } : null,
      ]}
      onPress={() => onPress(action)}
      accessibilityRole="button"
      accessibilityLabel={action.label}
    >
      <Text style={[styles.actionChipText, { color: action.primary ? brand.onPrimary : brand.primaryDark }]}>{action.label}</Text>
    </Pressable>)}
  </View>;
}

function AssistantProduct({ product, onOpen, onAdded }: { product: Product; onOpen: () => void; onAdded?: () => void }) {
  const { catalog, cart, setQuantity, add } = useStore();
  const brand = useBrand();
  const feedback = useCartFeedback();
  const imageRef = useRef<ComponentRef<typeof View>>(null);
  const available = saleAvailability(product) > 0;
  const price = cartLinePrice({ product });
  const image = product.image_url;
  const presentation = presentationLabel(product);
  const line = cart.find(item => cartLineKey(item) === cartLineKey({ product }));
  const qty = line?.quantity || 0;
  const changeQty = (event: GestureResponderEvent, next: number) => {
    event.stopPropagation();
    if (next > qty && !available) {
      feedback.showToast('Sin stock en tu zona ahora.', 'error');
      return;
    }
    if (next > qty) {
      const key = cartLineKey({ product });
      imageRef.current?.measureInWindow((x, y, width, height) => feedback.animateToCart({ x, y, width, height }, image || undefined));
      add(product, next - qty);
      feedback.showToast('Actualizado en el carrito');
      onAdded?.();
    } else if (next >= 1) {
      setQuantity(cartLineKey({ product }), next);
      feedback.showToast('Cantidad actualizada');
    }
  };
  const addOne = (event: GestureResponderEvent) => changeQty(event, qty + 1);
  const removeOne = (event: GestureResponderEvent) => {
    if (qty <= 1) return;
    changeQty(event, qty - 1);
  };
  const removeFromCart = (event: GestureResponderEvent) => {
    event.stopPropagation();
    if (qty < 1) return;
    setQuantity(cartLineKey({ product }), 0);
    feedback.showToast('Quitado del carrito');
  };
  return <View style={styles.productCard}>
    <Pressable style={styles.productOpen} onPress={onOpen} accessibilityRole="button" accessibilityLabel={`Ver producto ${product.name}`}>
      <View ref={imageRef} style={styles.productImage}><ProductImage uri={image} style={styles.image} iconSize={20} /></View>
      <View style={styles.productCopy}>
        {product.brand_ref ? <Text style={[styles.productBrand, { color: brand.primaryDark }]} numberOfLines={1}>{product.brand_ref}</Text> : null}
        <Text style={styles.productName} numberOfLines={2}>{product.name}</Text>
        {presentation ? <Text style={styles.productPresentation} numberOfLines={1}>{presentation}</Text> : null}
        <Text style={styles.productMeta}>{available ? `${formatStoreMoney(price, storeCurrency(catalog))} · En stock` : 'Agotado en tu zona'}</Text>
        <Text style={[styles.productFichaLink, { color: brand.primaryDark }]}>Ver producto →</Text>
      </View>
    </Pressable>
  <View style={styles.productActions}>
    {qty > 0 || available ? <View style={styles.productQtyRow}>
      <View style={styles.qtyBox}>
        <Pressable style={[styles.qtyButton, qty <= 1 && styles.disabled]} disabled={qty <= 1} onPress={removeOne} accessibilityRole="button" accessibilityLabel="Quitar una unidad">
          <Ionicons name="remove" size={16} color={brand.primaryDark} />
        </Pressable>
        <Text style={styles.qtyValue}>{qty}</Text>
        <Pressable style={[styles.qtyButton, !available && qty < 1 && styles.disabled]} disabled={!available && qty < 1} onPress={addOne} accessibilityRole="button" accessibilityLabel="Agregar una unidad">
          <Ionicons name="add" size={16} color={brand.primaryDark} />
        </Pressable>
      </View>
      {qty > 0 ? <Pressable style={styles.productTrash} onPress={removeFromCart} accessibilityRole="button" accessibilityLabel={`Eliminar ${product.name} del carrito`}>
        <Ionicons name="trash-outline" size={17} color="#9a4d42" />
      </Pressable> : null}
    </View> : <Pressable style={[styles.viewOnlyBtn, { borderColor: brand.primary }]} onPress={(event) => { event.stopPropagation(); onOpen(); }} accessibilityRole="button" accessibilityLabel={`Ver producto ${product.name}`}>
      <Text style={[styles.viewOnlyText, { color: brand.primaryDark }]}>Ver producto</Text>
    </Pressable>}
  </View>
  </View>;
}

const styles = StyleSheet.create({
  root: { width: '100%', maxWidth: '100%', maxHeight: '98%', flexShrink: 1, flexDirection: 'column', backgroundColor: '#fff', shadowOpacity: 0.18, shadowRadius: 24, shadowOffset: { width: 0, height: 10 }, overflow: 'hidden', borderRadius: 26, elevation: 16 },
  cartActions: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: 6, marginTop: 6 },
  cartActionBtn: { flexDirection: 'row', alignItems: 'center', gap: 4, minHeight: 34, paddingHorizontal: 10, borderWidth: 1, borderColor: '#d7e4cd', borderRadius: 999, backgroundColor: '#fff' },
  cartActionBtnActive: { backgroundColor: '#f4f8ec' },
  cartActionText: { fontSize: 10, fontWeight: '800' },
  cartActionBuy: { marginLeft: 'auto', paddingHorizontal: 12, justifyContent: 'center' },
  cartActionBuyText: { fontSize: 10, fontWeight: '900' },
  cartPanel: { maxHeight: 132, marginTop: 6, padding: 8, gap: 6, borderWidth: 1, borderColor: '#e2ebd8', borderRadius: 12, backgroundColor: '#fbfdf8' },
  cartPanelLine: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  cartPanelName: { flex: 1, minWidth: 0, fontSize: 10, fontWeight: '700', color: '#24382b' },
  cartPanelQty: { flexDirection: 'row', alignItems: 'center', borderWidth: 1, borderColor: '#d7e4cd', borderRadius: 8, overflow: 'hidden' },
  cartPanelQtyBtn: { width: 26, height: 28, alignItems: 'center', justifyContent: 'center' },
  cartPanelQtyVal: { minWidth: 16, textAlign: 'center', fontSize: 11, fontWeight: '800', color: '#24382b' },
  cartPanelTrash: { width: 28, height: 28, alignItems: 'center', justifyContent: 'center' },
  cartPanelPrice: { width: 58, textAlign: 'right', fontSize: 10, fontWeight: '800', color: '#52635a' },
  cartPanelFooter: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingTop: 2 },
  cartPanelTotal: { fontSize: 10, fontWeight: '900', color: '#24382b' },
  cartPanelLink: { fontSize: 10, fontWeight: '800', textDecorationLine: 'underline' },
  rootOpen: { padding: 14, borderWidth: 1, marginBottom: 8 },
  rootClosed: { padding: 0, borderWidth: 0 },
  topRow: { paddingBottom: 12, borderBottomWidth: 1, borderBottomColor: '#E5E7EB', minHeight: 56, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 },
  heading: { minWidth: 0, flex: 1, flexDirection: 'row', alignItems: 'center', gap: 10 },
  icon: { width: 38, height: 38, flexShrink: 0, alignItems: 'center', justifyContent: 'center', borderRadius: 13 },
  headingCopy: { minWidth: 0, flex: 1 },
  title: { fontSize: 15, lineHeight: 20, fontWeight: '800' },
  cartHint: { marginTop: 1, color: '#6B7280', fontSize: 10, fontWeight: '700' },
  minimize: { width: 44, height: 44, alignItems: 'center', justifyContent: 'center', borderRadius: 12 },
  composer: { minHeight: 48, marginTop: 8, flexShrink: 0, flexDirection: 'row', alignItems: 'center', gap: 7, paddingLeft: 12, paddingRight: 5, borderWidth: 1, borderColor: '#E5E7EB', borderRadius: 14, backgroundColor: '#F7F8FA' },
  input: { minWidth: 0, flex: 1, color: '#202124', fontSize: 13, outlineStyle: 'none' } as never,
  voice: { width: 44, height: 44, alignItems: 'center', justifyContent: 'center', borderRadius: 11, backgroundColor: '#EAF1F7' },
  send: { width: 44, height: 44, alignItems: 'center', justifyContent: 'center', borderRadius: 11 },
  sendDisabled: { opacity: 0.45 },
  expandedBody: { minHeight: 0, flex: 1, paddingTop: 9 },
  conversation: { flex: 1 },
  conversationContent: { gap: 8, paddingBottom: 4 },
  welcome: { alignItems: 'center', gap: 12, paddingTop: 28, paddingBottom: 16, paddingHorizontal: 8 },
  welcomeIcon: { width: 58, height: 58, borderRadius: 18, backgroundColor: '#FFF4C2', alignItems: 'center', justifyContent: 'center' },
  welcomeTitle: { fontSize: 19, lineHeight: 25, fontWeight: '800', textAlign: 'center' },
  emptyPrompt: { color: '#6B7280', fontSize: 12, lineHeight: 19, textAlign: 'center' },
  processing: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  message: { maxWidth: '94%', padding: 10, borderRadius: 13 },
  userMessage: { alignSelf: 'flex-end', borderBottomRightRadius: 4, backgroundColor: '#EAF1F7' },
  assistantMessage: { alignSelf: 'flex-start', borderBottomLeftRadius: 4, backgroundColor: '#F7F8FA' },
  errorMessage: { borderWidth: 1, borderColor: '#ead4cb', backgroundColor: '#fff9f6' },
  messageText: { color: '#202124', fontSize: 13, lineHeight: 20 },
  pending: { color: '#6B7280', fontSize: 11, lineHeight: 17 },
  listening: { color: '#003B71', fontSize: 11, fontWeight: '800', paddingVertical: 3 },
  errorText: { color: '#7b3326', fontSize: 11, lineHeight: 17 },
  suggestions: { flexDirection: 'row', flexWrap: 'wrap', gap: 7, paddingTop: 2 },
  suggestion: { minHeight: 36, justifyContent: 'center', paddingHorizontal: 10, borderWidth: 1, borderColor: '#E0E4EB', borderRadius: 999, backgroundColor: '#fff' },
  suggestionText: { fontSize: 12, fontWeight: '700' },
  actionChip: { alignSelf: 'flex-start', marginTop: 8, minHeight: 34, justifyContent: 'center', paddingHorizontal: 12, borderWidth: 1, borderRadius: 999, backgroundColor: '#fff' },
  actionRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginTop: 8 },
  actionChipText: { fontSize: 10, fontWeight: '800' },
  pickerRow: { marginTop: 8, gap: 6 },
  pickerHint: { fontSize: 10, fontWeight: '700', color: '#52635a' },
  pickerChip: { alignSelf: 'flex-start', minHeight: 32, justifyContent: 'center', paddingHorizontal: 10, borderWidth: 1, borderRadius: 999, backgroundColor: '#fbfdf8' },
  pickerChipText: { fontSize: 10, fontWeight: '800' },
  productCard: { marginTop: 8, padding: 8, gap: 8, borderWidth: 1, borderColor: '#e2ebd8', borderRadius: 12, backgroundColor: '#fff' },
  productActions: { flexDirection: 'row', alignItems: 'center', justifyContent: 'flex-end' },
  productQtyRow: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  productTrash: { width: 34, height: 38, alignItems: 'center', justifyContent: 'center' },
  productOpen: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  productFichaLink: { marginTop: 4, fontSize: 10, fontWeight: '800' },
  viewOnlyBtn: { minHeight: 34, paddingHorizontal: 12, justifyContent: 'center', borderWidth: 1, borderRadius: 10, backgroundColor: '#fbfdf8' },
  viewOnlyText: { fontSize: 10, fontWeight: '900' },
  productImage: { width: 48, height: 48, flexShrink: 0, alignItems: 'center', justifyContent: 'center', overflow: 'hidden', borderRadius: 10, backgroundColor: '#EAF1F7' },
  image: { width: '100%', height: '100%' },
  productCopy: { minWidth: 0, flex: 1 },
  productBrand: { fontSize: 9, fontWeight: '800', letterSpacing: 0.4, textTransform: 'uppercase' },
  productName: { color: '#202124', fontSize: 10, lineHeight: 14, fontWeight: '700' },
  productPresentation: { marginTop: 1, color: '#6B7280', fontSize: 9, lineHeight: 12 },
  productMeta: { marginTop: 3, color: '#6B7280', fontSize: 10, fontWeight: '700' },
  add: { width: 38, height: 38, alignItems: 'center', justifyContent: 'center', borderRadius: 11 },
  qtyBox: { height: 38, flexDirection: 'row', alignItems: 'center', borderWidth: 1, borderColor: '#E5E7EB', borderRadius: 11, overflow: 'hidden' },
  qtyButton: { width: 28, height: 38, alignItems: 'center', justifyContent: 'center' },
  qtyValue: { minWidth: 18, textAlign: 'center', color: '#202124', fontSize: 12, fontWeight: '800' },
  disabled: { opacity: 0.4 },
});
