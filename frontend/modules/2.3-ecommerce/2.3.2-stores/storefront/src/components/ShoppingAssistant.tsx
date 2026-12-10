import { storefrontConfig } from '@/config';
import Ionicons from '@expo/vector-icons/Ionicons';
import { useRouter } from 'expo-router';
import { type ComponentRef, useEffect, useMemo, useRef, useState } from 'react';
import { AccessibilityInfo, ActivityIndicator, Animated, Platform, Pressable, ScrollView, StyleSheet, Text, TextInput, View, useWindowDimensions, type GestureResponderEvent } from 'react-native';
import { assistantConfigured, sendAssistantMessage } from '../api';
import { formatStoreMoney, storeCurrency } from '../money';
import { presentationLabel } from '../standalone-presentations';
import { cartLineKey, cartLinePrice, saleAvailability, type Product } from '../types';
import { useStore } from '../store/StoreProvider';
import { useBrand } from '../brand';
import { matchesSmartSearch } from '../smart-search';
import { ProductImage } from './ProductImage';
import { useCartFeedback } from './CartFeedback';

const ASSISTANT_IDLE_MS = 45_000;
const COLLAPSED_HEIGHT = 0;
const EXPANDED_HEIGHT_DESKTOP = 780;

type AssistantMessage = {
  id: string;
  role: 'user' | 'assistant';
  text: string;
  productIds?: string[];
  showAddAll?: boolean;
  showCart?: boolean;
  showCheckout?: boolean;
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

export function ShoppingAssistant({ expanded, onExpandedChange, promptRequest }: { expanded: boolean; onExpandedChange: (expanded: boolean) => void; promptRequest?: { id: number; prompt: string } }) {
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
  const [reducedMotion, setReducedMotion] = useState(false);
  const [lastActivity, setLastActivity] = useState(0);
  const [checkout, setCheckout] = useState<CheckoutDraft | null>(null);
  const conversationRef = useRef<ComponentRef<typeof ScrollView> | null>(null);
  const recognitionRef = useRef<SpeechRecognitionLike | null>(null);
  const lastPromptRequest = useRef(0);
  const lastProductIds = useRef<string[]>([]);
  const lastQuantities = useRef<Map<string, number>>(new Map());
  const [height] = useState(() => new Animated.Value(COLLAPSED_HEIGHT));
  const expandedWidth = Math.min(430, Math.max(300, Math.min(width - 20, width * 0.92)));
  const expandedHeight = width < 600
    ? Math.max(560, Math.min(Math.round(windowHeight * 0.92), windowHeight - 78))
    : EXPANDED_HEIGHT_DESKTOP;
  const productById = useMemo(() => new Map((catalog?.products ?? []).map(product => [product.id, product])), [catalog?.products]);
  const currency = storeCurrency(catalog);
  const cartTotal = useMemo(
    () => cart.reduce((sum, line) => sum + cartLinePrice(line) * line.quantity, 0),
    [cart],
  );

  const matchPageCatalog = (normalized: string, limit = 6) => (catalog?.products ?? [])
    .filter(product => matchesSmartSearch(
      product,
      normalized,
      catalog?.categories ?? [],
      catalog?.store.configuration?.discovery,
    ))
    .slice(0, limit)
    .map(product => product.id);

  const touch = () => setLastActivity(activity => activity + 1);
  const expand = () => {
    touch();
    onExpandedChange(true);
  };

  const pushAssistant = (text: string, extras: Partial<AssistantMessage> = {}) => {
    setMessages(current => [...current, { id: createId(), role: 'assistant', text, ...extras }]);
  };

  const cartSummaryText = () => {
    if (!cart.length) return 'Tu carrito está vacío. Busca un producto o arma una receta para llenarlo.';
    const lines = cart.slice(0, 8).map(line => `• ${line.product.name} x${line.quantity} — ${formatStoreMoney(cartLinePrice(line) * line.quantity, currency)}`);
    return `Tu carrito (${cart.length} ítem${cart.length === 1 ? '' : 's'}):\n${lines.join('\n')}\nTotal: ${formatStoreMoney(cartTotal, currency)}\nPuedes decir “quita X”, “pon 2 de Y” o “quiero pagar”.`;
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

  const handleLocalCartCommand = (normalized: string): boolean => {
    const q = normalizeText(normalized);

    if (/(agregar todo|anade todo|añade todo|mete todo|agrega todo)/.test(q)) {
      const added = addProductsById(lastProductIds.current, lastQuantities.current);
      pushAssistant(added
        ? `Agregué ${added} producto${added === 1 ? '' : 's'} al carrito. ¿Seguimos con la compra? Di “quiero pagar”.`
        : 'No pude agregar esos productos. Revisa disponibilidad o elige otras tarjetas.');
      return true;
    }

    if (/(ver carrito|mi carrito|mostrar carrito|que llevo)/.test(q)) {
      pushAssistant(cartSummaryText(), { showCart: true, showCheckout: cart.length > 0 });
      return true;
    }

    if (/(vaciar carrito|limpiar carrito|borra el carrito)/.test(q)) {
      clearCart();
      setCheckout(null);
      pushAssistant('Listo, vacié el carrito.');
      return true;
    }

    const removeMatch = q.match(/(?:quita|sacar|saca|elimina|remover)\s+(.+)/);
    if (removeMatch) {
      const needle = removeMatch[1].trim();
      const line = cart.find(item => normalizeText(item.product.name).includes(needle) || normalizeText(item.product.brand_ref || '').includes(needle));
      if (!line) {
        pushAssistant('No encontré ese producto en tu carrito.');
        return true;
      }
      setQuantity(cartLineKey(line), 0);
      pushAssistant(`Quité ${line.product.name} del carrito.`, { showCart: true });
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
          setCheckout({ paso: 'direccion', metodo_entrega: 'delivery' });
          pushAssistant('Delivery. ¿Cuál es tu dirección o zona de entrega?');
          return true;
        }
        if (/retiro|sede|pickup|nodo/.test(q)) {
          setCheckout({ paso: 'sede', metodo_entrega: 'retiro' });
          pushAssistant('Retiro en sede. ¿En qué nodo o sede lo retiras?');
          return true;
        }
      }
      if (checkout.paso === 'direccion' || checkout.paso === 'sede') {
        setCheckout({ ...checkout, paso: 'pago', detalle: normalized });
        pushAssistant('¿Cómo pagas? Puedes elegir pago móvil, transferencia, efectivo o punto.');
        return true;
      }
      if (checkout.paso === 'pago') {
        let pago = 'pago_movil';
        if (/transfer/.test(q)) pago = 'transferencia';
        else if (/efectivo/.test(q)) pago = 'efectivo';
        else if (/punto/.test(q)) pago = 'punto';
        else if (/zelle/.test(q)) pago = 'zelle';
        else if (/movil|móvil|pago movil|pago móvil/.test(q)) pago = 'pago_movil';
        else {
          pushAssistant('Elige un método: pago móvil, transferencia, efectivo o punto.');
          return true;
        }
        setCheckout({ ...checkout, paso: 'resumen', pago });
        pushAssistant(
          `Resumen de compra:\n${cartSummaryText()}\nEntrega: ${checkout.metodo_entrega === 'retiro' ? 'Retiro' : 'Delivery'}${checkout.detalle ? ` · ${checkout.detalle}` : ''}\nPago: ${pago.replace('_', ' ')}\n\n¿Confirmas el pedido?`,
          { showCheckout: true },
        );
        return true;
      }
      if (checkout.paso === 'resumen' || checkout.paso === 'confirmar') {
        if (/si|sí|confirmo|confirma|dale|ok|acepto/.test(q)) {
          setCheckout(null);
          pushAssistant('Perfecto. Te llevo al checkout para terminar el pago con estos datos.');
          router.push('/checkout');
          return true;
        }
        if (/no|cancel|despues|después/.test(q)) {
          setCheckout(null);
          pushAssistant('Dejé la compra en pausa. Puedes seguir editando el carrito cuando quieras.');
          return true;
        }
      }
    }

    if (/(quiero pagar|quiero comprar|hacer pedido|finalizar compra|pagar ahora|checkout)/.test(q)) {
      if (!cart.length) {
        pushAssistant('Tu carrito está vacío. Agrega productos o di “agregar todo” sobre una receta.');
        return true;
      }
      setCheckout({ paso: 'entrega' });
      pushAssistant('Vamos a cerrar tu compra. ¿Lo quieres por delivery o retiro en sede?', { showCart: true });
      return true;
    }

    return false;
  };

  useEffect(() => {
    if (Platform.OS === 'web' && typeof window !== 'undefined' && window.matchMedia) {
      const preference = window.matchMedia('(prefers-reduced-motion: reduce)');
      const update = () => setReducedMotion(preference.matches);
      update();
      preference.addEventListener?.('change', update);
      return () => preference.removeEventListener?.('change', update);
    }
    let active = true;
    void AccessibilityInfo.isReduceMotionEnabled().then(value => { if (active) setReducedMotion(value); });
    const subscription = AccessibilityInfo.addEventListener('reduceMotionChanged', setReducedMotion);
    return () => { active = false; subscription.remove(); };
  }, []);

  useEffect(() => {
    Animated.timing(height, {
      toValue: expanded ? expandedHeight : COLLAPSED_HEIGHT,
      duration: reducedMotion ? 0 : 230,
      useNativeDriver: false,
    }).start();
  }, [expanded, expandedHeight, height, reducedMotion]);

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

  const send = async (value = query) => {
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

    if (!assistantConfigured) {
      const matches = (catalog?.products ?? []).filter(product => matchesSmartSearch(
        product,
        normalized,
        catalog?.categories ?? [],
        catalog?.store.configuration?.discovery,
      )).slice(0, 5);
      lastProductIds.current = matches.map(product => product.id);
      lastQuantities.current = new Map();
      setMessages(current => [...current, {
        id: createId(),
        role: 'assistant',
        text: matches.length
          ? 'El asistente conversacional no está disponible ahora. Estos productos del catálogo coinciden con tu búsqueda:'
          : 'El asistente conversacional no está disponible ahora y no encontré productos coincidentes en el catálogo.',
        productIds: matches.map(product => product.id),
        showAddAll: matches.length > 1,
      }]);
      touch();
      return;
    }

    setSending(true);
    try {
      const result = await sendAssistantMessage(normalized, conversationId, selectedNode || undefined);
      setConversationId(result.conversation_id);

      if (result.accion === 'ver_carrito') {
        pushAssistant(cartSummaryText(), { showCart: true, showCheckout: cart.length > 0 });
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
            { showCart: true, showCheckout: true },
          );
          touch();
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
        replyText = `${result.message}\n\nEstos productos del catálogo de la tienda encajan con tu consulta:`;
      } else if (fromPageCatalog.length && (fromAgent.length || fromMercado.length)) {
        const extras = fromPageCatalog.filter(id => !fromAgent.includes(id) && !fromMercado.includes(id));
        if (extras.length) replyText = `${result.message}\n\nTambién encontré estas opciones del catálogo:`;
      }
      setMessages(current => [...current, {
        id: createId(),
        role: 'assistant',
        text: replyText,
        productIds,
        showAddAll: productIds.length > 1,
        showCheckout: result.accion === 'checkout',
      }]);
      touch();
    } catch {
      const fallbackIds = matchPageCatalog(normalized);
      lastProductIds.current = fallbackIds;
      lastQuantities.current = new Map();
      if (fallbackIds.length) {
        setMessages(current => [...current, {
          id: createId(),
          role: 'assistant',
          text: 'El asistente tardó en responder, pero estos productos del catálogo de la tienda coinciden con tu búsqueda:',
          productIds: fallbackIds,
          showAddAll: fallbackIds.length > 1,
        }]);
      } else {
        setError('No pude conectar con el asistente. Inténtalo de nuevo o usa el buscador de productos.');
      }
      touch();
    } finally {
      setSending(false);
    }
  };

  const startVoice = () => {
    expand();
    if (dictating) {
      recognitionRef.current?.stop();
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
      recognition.lang = 'es';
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
        setDictating(false);
        touch();
      };
      recognitionRef.current = recognition;
      setError('');
      setDictating(true);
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
    ...(assistantConfigured && isSalas ? [
      { label: 'Receita rápida', prompt: 'Sugere uma receita rápida com produtos da loja.' },
      { label: 'Ver carrinho', prompt: 'Ver carrito' },
      { label: 'Finalizar compra', prompt: 'Quiero pagar' },
    ] : assistantConfigured ? [
      { label: 'Arepas de queso', prompt: 'Quiero hacer arepas de queso' },
      { label: 'Receta rápida', prompt: 'Dame una receta rápida con pollo' },
      { label: 'Buscar harina', prompt: 'Busca harina de maíz en el catálogo' },
      { label: 'Ver carrito', prompt: 'Ver carrito' },
      { label: 'Quiero pagar', prompt: 'Quiero pagar' },
    ] : []),
    ...(catalog?.categories.slice(0, 2).map(category => ({ label: category.name, prompt: isSalas ? `Procura produtos de ${category.name}` : `Busca productos de ${category.name}` })) ?? []),
  ];

  return <Animated.View pointerEvents={expanded ? 'auto' : 'none'} accessibilityElementsHidden={!expanded} importantForAccessibility={expanded ? 'auto' : 'no-hide-descendants'} style={[styles.root, expanded ? styles.rootOpen : styles.rootClosed, expanded && { width: expandedWidth }, { borderColor: brand.primarySoft, height, shadowColor: brand.primaryDark }]} accessibilityLabel={assistantTitle}>
    {expanded ? <View style={styles.topRow}>
      <Pressable style={styles.heading} onPress={expand} accessibilityRole="button" accessibilityLabel={expanded ? 'Asistente expandido' : 'Expandir asistente'} accessibilityState={{ expanded }}>
        <View style={[styles.icon, { backgroundColor: brand.primarySoft }]}><Ionicons name="sparkles" size={19} color={brand.primaryDark} /></View>
        <View style={styles.headingCopy}>
          <Text style={[styles.title, { color: brand.primaryDark }]}>{assistantTitle}</Text>
          {cart.length ? <Text style={styles.cartHint}>{cart.length} {isSalas ? 'no carrinho' : 'en carrito'} · {formatStoreMoney(cartTotal, currency)}</Text> : null}
        </View>
      </Pressable>
      {expanded ? <Pressable style={[styles.minimize, { backgroundColor: brand.primarySoft }]} onPress={minimize} accessibilityRole="button" accessibilityLabel="Minimizar asistente IA">
        <Ionicons name="chevron-down" size={19} color={brand.primaryDark} />
      </Pressable> : null}
    </View> : null}

    {expanded ? <View style={styles.expandedBody}>
      <ScrollView
        ref={conversationRef}
        style={styles.conversation}
        contentContainerStyle={styles.conversationContent}
        keyboardShouldPersistTaps="handled"
        onScrollBeginDrag={touch}
      >
        {!messages.length ? <Text style={styles.emptyPrompt}>{isSalas
          ? assistantConfigured ? 'Posso sugerir receitas, procurar produtos e ajudar-te a fazer compras.' : 'O assistente está indisponível. Podes procurar produtos no catálogo.'
          : assistantConfigured ? 'Puedo armarte recetas, buscar productos del catálogo y ayudarte a comprar por el chat.' : 'El asistente no está conectado. Puedes buscar productos del catálogo.'}</Text> : null}
        {messages.map(message => <View key={message.id} style={[styles.message, message.role === 'user' ? styles.userMessage : styles.assistantMessage, message.role === 'user' && { backgroundColor: brand.primarySoft }]}>
          <Text style={[styles.messageText, message.role === 'user' && { color: brand.primaryDark }]}>{message.text}</Text>
          {message.productIds?.map(id => {
            const product = productById.get(id);
            return product ? <AssistantProduct key={`${message.id}:${id}`} product={product} onAdd={() => { add(product); touch(); }} onOpen={() => { touch(); router.push({ pathname: '/product/[id]', params: { id } }); }} /> : null;
          })}
          {message.showAddAll && message.productIds?.length ? <Pressable style={[styles.actionChip, { borderColor: brand.primary }]} onPress={() => { const added = addProductsById(message.productIds || []); pushAssistant(added ? `Agregué ${added} productos al carrito.` : 'No pude agregar esos productos.'); touch(); }} accessibilityRole="button">
            <Text style={[styles.actionChipText, { color: brand.primaryDark }]}>Agregar todo al carrito</Text>
          </Pressable> : null}
          {message.showCart ? <Pressable style={[styles.actionChip, { borderColor: brand.primary }]} onPress={() => { pushAssistant(cartSummaryText(), { showCheckout: cart.length > 0 }); touch(); }} accessibilityRole="button">
            <Text style={[styles.actionChipText, { color: brand.primaryDark }]}>Actualizar resumen</Text>
          </Pressable> : null}
          {message.showCheckout ? <Pressable style={[styles.actionChip, { backgroundColor: brand.primary, borderColor: brand.primary }]} onPress={() => { if (!cart.length) { pushAssistant('Tu carrito está vacío.'); return; } setCheckout({ paso: 'entrega' }); pushAssistant('¿Delivery o retiro en sede?'); touch(); }} accessibilityRole="button">
            <Text style={[styles.actionChipText, { color: brand.primaryDark }]}>Continuar compra</Text>
          </Pressable> : null}
        </View>)}
        {sending ? <View style={[styles.message, styles.assistantMessage]}><Text style={styles.pending}>Estoy preparando una respuesta…</Text></View> : null}
        {dictating ? <Text style={[styles.listening, { color: brand.primaryDark }]} accessibilityLiveRegion="polite">Escuchando… Habla ahora.</Text> : null}
        {error ? <View style={[styles.message, styles.errorMessage]}><Text style={styles.errorText}>{error}</Text></View> : null}
        {suggestions.length ? <View style={styles.suggestions}>
          {suggestions.map(item => <Pressable key={item.label} style={styles.suggestion} onPress={() => { touch(); void send(item.prompt); }} accessibilityRole="button">
            <Text style={[styles.suggestionText, { color: brand.primaryDark }]}>{item.label}</Text>
          </Pressable>)}
        </View> : null}
      </ScrollView>
    </View> : null}

    <View style={[styles.composer, { borderColor: brand.primarySoft, backgroundColor: '#f8fafe' }]}>
      <TextInput
        value={query}
        onFocus={expand}
        onChangeText={value => { setQuery(value); expand(); }}
        onSubmitEditing={() => void send()}
        editable={!sending}
        placeholder={isSalas ? 'Receitas, produtos ou compras…' : 'Recetas, productos o compra…'}
        placeholderTextColor="#69766d"
        style={styles.input}
        returnKeyType="send"
        accessibilityLabel="Escribe productos, recetas o consultas de compra"
      />
      <Pressable style={[styles.voice, { backgroundColor: brand.primarySoft }, dictating && styles.voiceActive]} onPress={startVoice} accessibilityRole="button" accessibilityLabel={dictating ? 'Detener dictado' : 'Grabar voz'} accessibilityState={{ selected: dictating }}>
        <Ionicons name={dictating ? 'mic' : 'mic-outline'} size={19} color={brand.primaryDark} />
      </Pressable>
      <Pressable style={[styles.send, { backgroundColor: brand.primary }, (!query.trim() || sending) && styles.sendDisabled]} disabled={!query.trim() || sending} onPress={() => void send()} accessibilityRole="button" accessibilityLabel="Enviar mensaje al asistente">
        <Ionicons name={sending ? 'hourglass-outline' : 'arrow-up'} size={18} color={brand.primaryDark} />
      </Pressable>
    </View>
  </Animated.View>;
}

function AssistantProduct({ product, onAdd, onOpen }: { product: Product; onAdd: () => void; onOpen: () => void }) {
  const { catalog, cart, setQuantity, add } = useStore();
  const brand = useBrand();
  const feedback = useCartFeedback();
  const imageRef = useRef<ComponentRef<typeof View>>(null);
  const addLock = useRef(false);
  const [adding, setAdding] = useState(false);
  const available = saleAvailability(product) > 0;
  const price = cartLinePrice({ product });
  const image = product.image_url;
  const presentation = presentationLabel(product);
  const line = cart.find(item => item.product.id === product.id && !item.variant);
  const qty = line?.quantity || 0;
  const addOne = (event: GestureResponderEvent) => {
    event.stopPropagation();
    const key = cartLineKey({ product });
    if (!available || addLock.current || !feedback.claimAdd(key)) return;
    addLock.current = true;
    setAdding(true);
    imageRef.current?.measureInWindow((x, y, width, height) => feedback.animateToCart({ x, y, width, height }, image || undefined));
    try {
      onAdd();
      feedback.showToast('Agregado al carrito');
      setTimeout(() => { feedback.releaseAdd(key); addLock.current = false; setAdding(false); }, 560);
    } catch {
      feedback.releaseAdd(key);
      addLock.current = false;
      setAdding(false);
      feedback.showToast('No se pudo agregar el producto. Inténtalo de nuevo.', 'error');
    }
  };
  return <View style={styles.product}>
    <Pressable style={styles.productOpen} onPress={onOpen} accessibilityRole="button" accessibilityLabel={`Ver ${product.name}`}>
      <View ref={imageRef} style={[styles.productImage, { backgroundColor: brand.primarySoft }]}><ProductImage uri={image} style={styles.image} iconSize={20} /></View>
      <View style={styles.productCopy}>
        {product.brand_ref ? <Text style={[styles.productBrand, { color: brand.primaryDark }]} numberOfLines={1}>{product.brand_ref}</Text> : null}
        <Text style={styles.productName} numberOfLines={2}>{product.name}</Text>
        {presentation ? <Text style={styles.productPresentation} numberOfLines={1}>{presentation}</Text> : null}
        <Text style={styles.productMeta}>{available ? `${formatStoreMoney(price, storeCurrency(catalog))} · Disponible` : 'Sin stock'}</Text>
      </View>
    </Pressable>
    {qty > 0 ? <View style={[styles.qtyBox, { borderColor: brand.primarySoft }]}>
      <Pressable style={styles.qtyButton} onPress={() => setQuantity(cartLineKey({ product }), qty - 1)} accessibilityRole="button" accessibilityLabel="Quitar una unidad">
        <Ionicons name="remove" size={16} color={brand.primaryDark} />
      </Pressable>
      <Text style={styles.qtyValue}>{qty}</Text>
      <Pressable style={styles.qtyButton} disabled={!available} onPress={() => add(product, 1)} accessibilityRole="button" accessibilityLabel="Agregar una unidad">
        <Ionicons name="add" size={16} color={brand.primaryDark} />
      </Pressable>
    </View> : <Pressable style={[styles.add, { backgroundColor: available ? brand.primary : '#e6e9e5' }, adding && styles.disabled]} disabled={!available || adding} onPress={addOne} accessibilityRole="button" accessibilityLabel={available ? `Agregar ${product.name} al carrito` : `${product.name} no disponible`} accessibilityState={{ disabled: !available || adding, busy: adding }}>
      {adding ? <ActivityIndicator size="small" color={brand.primaryDark} /> : <Ionicons name="add" size={20} color={available ? brand.primaryDark : '#6b7280'} />}
    </Pressable>}
  </View>;
}

const styles = StyleSheet.create({
  root: { width: '100%', maxWidth: 430, flexDirection: 'column', backgroundColor: '#fff', shadowOpacity: 0.18, shadowRadius: 24, shadowOffset: { width: 0, height: 10 }, overflow: 'hidden', borderRadius: 26, elevation: 16 },
  rootOpen: { padding: 14, borderWidth: 1, marginBottom: 8 },
  rootClosed: { padding: 0, borderWidth: 0 },
  topRow: { minHeight: 42, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 },
  heading: { minWidth: 0, flex: 1, flexDirection: 'row', alignItems: 'center', gap: 10 },
  icon: { width: 38, height: 38, flexShrink: 0, alignItems: 'center', justifyContent: 'center', borderRadius: 13 },
  headingCopy: { minWidth: 0, flex: 1 },
  title: { fontSize: 15, lineHeight: 20, fontWeight: '800' },
  cartHint: { marginTop: 1, color: '#5b6b60', fontSize: 10, fontWeight: '700' },
  minimize: { width: 42, height: 42, alignItems: 'center', justifyContent: 'center', borderRadius: 12 },
  composer: { minHeight: 48, marginTop: 8, flexShrink: 0, flexDirection: 'row', alignItems: 'center', gap: 7, paddingLeft: 12, paddingRight: 5, borderWidth: 1, borderColor: '#d7e4cd', borderRadius: 14, backgroundColor: '#fbfdf8' },
  input: { minWidth: 0, flex: 1, color: '#20362a', fontSize: 13, outlineStyle: 'none' } as never,
  voice: { width: 38, height: 38, alignItems: 'center', justifyContent: 'center', borderRadius: 11, backgroundColor: '#f0f5e7' },
  voiceActive: { backgroundColor: '#e3efbf' },
  send: { width: 38, height: 38, alignItems: 'center', justifyContent: 'center', borderRadius: 11 },
  sendDisabled: { opacity: 0.45 },
  expandedBody: { minHeight: 0, flex: 1, paddingTop: 9 },
  conversation: { flex: 1 },
  conversationContent: { gap: 8, paddingBottom: 4 },
  emptyPrompt: { paddingHorizontal: 3, paddingTop: 2, color: '#59685e', fontSize: 11, lineHeight: 17 },
  message: { maxWidth: '94%', padding: 10, borderRadius: 13 },
  userMessage: { alignSelf: 'flex-end', borderBottomRightRadius: 4, backgroundColor: '#eff5df' },
  assistantMessage: { alignSelf: 'flex-start', borderBottomLeftRadius: 4, backgroundColor: '#f5f7f3' },
  errorMessage: { borderWidth: 1, borderColor: '#ead4cb', backgroundColor: '#fff9f6' },
  messageText: { color: '#283c2f', fontSize: 11, lineHeight: 17 },
  pending: { color: '#52635a', fontSize: 11, lineHeight: 17 },
  listening: { color: '#0052bc', fontSize: 11, fontWeight: '800', paddingVertical: 3 },
  errorText: { color: '#7b3326', fontSize: 11, lineHeight: 17 },
  suggestions: { flexDirection: 'row', flexWrap: 'wrap', gap: 7, paddingTop: 2 },
  suggestion: { minHeight: 36, justifyContent: 'center', paddingHorizontal: 10, borderWidth: 1, borderColor: '#dbe6cf', borderRadius: 999, backgroundColor: '#fff' },
  suggestionText: { fontSize: 10, fontWeight: '700' },
  actionChip: { alignSelf: 'flex-start', marginTop: 8, minHeight: 34, justifyContent: 'center', paddingHorizontal: 12, borderWidth: 1, borderRadius: 999, backgroundColor: '#fff' },
  actionChipText: { fontSize: 10, fontWeight: '800' },
  product: { minHeight: 58, marginTop: 8, flexDirection: 'row', alignItems: 'center', gap: 8 },
  productOpen: { minWidth: 0, flex: 1, flexDirection: 'row', alignItems: 'center', gap: 8 },
  productImage: { width: 48, height: 48, flexShrink: 0, alignItems: 'center', justifyContent: 'center', overflow: 'hidden', borderRadius: 10, backgroundColor: '#eef4e4' },
  image: { width: '100%', height: '100%' },
  productCopy: { minWidth: 0, flex: 1 },
  productBrand: { fontSize: 9, fontWeight: '800', letterSpacing: 0.4, textTransform: 'uppercase' },
  productName: { color: '#24382b', fontSize: 10, lineHeight: 14, fontWeight: '700' },
  productPresentation: { marginTop: 1, color: '#6a776d', fontSize: 9, lineHeight: 12 },
  productMeta: { marginTop: 3, color: '#52635a', fontSize: 10, fontWeight: '700' },
  add: { width: 38, height: 38, alignItems: 'center', justifyContent: 'center', borderRadius: 11 },
  qtyBox: { height: 38, flexDirection: 'row', alignItems: 'center', borderWidth: 1, borderColor: '#d7e4cd', borderRadius: 11, overflow: 'hidden' },
  qtyButton: { width: 28, height: 38, alignItems: 'center', justifyContent: 'center' },
  qtyValue: { minWidth: 18, textAlign: 'center', color: '#24382b', fontSize: 12, fontWeight: '800' },
  disabled: { opacity: 0.4 },
});
