import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type PropsWithChildren } from 'react';
import { completeLoginIfNeeded, isAuthenticated } from '../auth';
import { loadCatalog } from '../api';
import { readCatalogCache, writeCatalogCache } from '../catalog-cache.mjs';
import { storefrontScope } from '../config';
import { configureStoreLocalization, storeLocalization, localePreferenceKey } from '../storefront-copy';
import { cartLineAvailability, cartLineKey, mergeCartLines, resolveCartVariant, type CartLine, type Product, type ProductVariant, type StorefrontCatalog } from '../types';

type StoreState = {
  catalog: StorefrontCatalog | null;
  cart: CartLine[];
  authenticated: boolean;
  loading: boolean;
  sessionLoading: boolean;
  sessionError: string;
  error: string;
  selectedNode: string;
  locale: string;
  enabledLocales: string[];
  selectLocale: (locale: string) => void;
  selectNode: (id: string) => Promise<void>;
  add: (product: Product, quantity?: number, variant?: ProductVariant) => void;
  setQuantity: (id: string, quantity: number) => void;
  clearCart: () => void;
  refreshCatalog: () => Promise<void>;
  refreshSession: () => Promise<void>;
};

const StoreContext = createContext<StoreState | null>(null);
const cartKey = () => `mastererp.storefront.cart:${storefrontScope()}`;
const nodeKey = () => `mastererp.storefront.node:${storefrontScope()}`;
function initialNode() { return typeof localStorage === 'undefined' ? '' : localStorage.getItem(nodeKey()) || ''; }
const cachedCatalog = () => typeof localStorage === 'undefined'
  ? null
  : readCatalogCache(localStorage, storefrontScope()) as StorefrontCatalog | null;
function initialCart(): CartLine[] {
  if (typeof sessionStorage === 'undefined') return [];
  try { return mergeCartLines(JSON.parse(sessionStorage.getItem(cartKey()) || '[]') as CartLine[]); }
  catch { sessionStorage.removeItem(cartKey()); return []; }
}
const friendlyCatalogError = (reason: unknown, fallback = 'No se pudo abrir la tienda.') => {
  const message = reason instanceof Error ? reason.message.trim() : '';
  return !message ? fallback : /failed to fetch|network request failed|timeout|abort/i.test(message)
    ? 'No pudimos conectarnos con la tienda. Revisa tu conexión e inténtalo nuevamente.'
    : message;
};

export function StoreProvider({ children }: PropsWithChildren) {
  const initialCatalog = useMemo(() => {
    const cached = cachedCatalog();
    configureStoreLocalization(cached?.store.configuration);
    return cached;
  }, []);
  const initialSelectedNode = useMemo(() => initialNode() || initialCatalog?.store.node_id || '', [initialCatalog]);
  const [catalog, setCatalog] = useState<StorefrontCatalog | null>(initialCatalog);
  const [cart, setCart] = useState<CartLine[]>(initialCart);
  const [authenticated, setAuthenticated] = useState(false);
  const [loading, setLoading] = useState(initialCatalog === null);
  const [sessionLoading, setSessionLoading] = useState(true);
  const [sessionError, setSessionError] = useState('');
  const [error, setError] = useState('');
  const [selectedNode, setSelectedNode] = useState(initialSelectedNode);
  const [localization, setLocalization] = useState(storeLocalization);

  const catalogRequest = useRef(0);

  const requestCatalog = useCallback(async (
    node: string,
    options: { background?: boolean; errorMessage?: string; onComplete?: (catalog: StorefrontCatalog) => void } = {},
  ) => {
    const request = ++catalogRequest.current;
    if (!options.background) setLoading(true);
    setError('');
    const publish = (next: StorefrontCatalog) => {
      setLocalization(configureStoreLocalization(next.store.configuration));
      setCatalog(next);
      setSelectedNode(next.store.node_id);
      setLoading(false);
    };
    try {
      const next = await loadCatalog(node || undefined, progress => {
        if (request === catalogRequest.current) publish(progress);
      });
      if (request !== catalogRequest.current) return;
      publish(next);
      if (typeof localStorage !== 'undefined') {
        localStorage.setItem(nodeKey(), next.store.node_id);
        writeCatalogCache(localStorage, storefrontScope(), next);
      }
      options.onComplete?.(next);
    } catch (reason) {
      if (request === catalogRequest.current && !options.background) {
        setError(friendlyCatalogError(reason, options.errorMessage));
      }
    } finally {
      if (request === catalogRequest.current) setLoading(false);
    }
  }, []);

  const refreshCatalog = useCallback(() => requestCatalog(selectedNode), [requestCatalog, selectedNode]);

  useEffect(() => {
    const request = catalogRequest.current;
    queueMicrotask(() => {
      if (request === catalogRequest.current) {
        void requestCatalog(initialSelectedNode, { background: initialCatalog !== null });
      }
    });
    return () => { catalogRequest.current += 1; };
  }, [initialCatalog, initialSelectedNode, requestCatalog]);

  useEffect(() => {
    let cancelled = false;
    completeLoginIfNeeded()
      .then(session => { if (!cancelled) setAuthenticated(session); })
      .catch(reason => {
        if (cancelled) return;
        setAuthenticated(isAuthenticated());
        setSessionError(reason instanceof Error ? reason.message : 'No se pudo recuperar la sesión.');
      })
      .finally(() => { if (!cancelled) setSessionLoading(false); });
    return () => { cancelled = true; };
  }, []);

  useEffect(() => {
    if (!authenticated) return;
    const timer = setInterval(() => {
      if (!isAuthenticated()) setAuthenticated(false);
    }, 15000);
    return () => clearInterval(timer);
  }, [authenticated]);

  useEffect(() => { if (!loading && typeof sessionStorage !== 'undefined') sessionStorage.setItem(cartKey(), JSON.stringify(cart)); }, [cart, loading]);

  const value = useMemo<StoreState>(() => ({
    catalog, cart, authenticated, loading, sessionLoading, sessionError, error, selectedNode,
    locale: localization.locale,
    enabledLocales: localization.enabledLocales,
    selectLocale: locale => {
      if (!localization.enabledLocales.includes(locale)) return;
      try { if (typeof localStorage !== 'undefined') localStorage.setItem(localePreferenceKey(), locale); }
      catch { /* The preference still works without browser storage. */ }
      setLocalization(configureStoreLocalization(catalog?.store.configuration, locale));
    },
    add: (product, quantity = 1, variant) => setCart(lines => {
      const resolvedVariant = resolveCartVariant(product, variant);
      const key = cartLineKey({ product, variant: resolvedVariant });
      const updated = (() => {
        const index = lines.findIndex(line => cartLineKey(line) === key);
        if (index >= 0) {
          return lines.map((line, i) => i === index
            ? { ...line, product, quantity: line.quantity + quantity, variant: line.variant ?? resolvedVariant }
            : line);
        }
        return [...lines, { product, quantity, variant: resolvedVariant }];
      })();
      return mergeCartLines(updated);
    }),
    setQuantity: (id, quantity) => setCart(lines => quantity < 1
      ? lines.filter(line => cartLineKey(line) !== id)
      : lines.map(line => cartLineKey(line) === id ? { ...line, quantity } : line)),
    clearCart: () => setCart([]),
    selectNode: async id => {
      if (!id || id === selectedNode) return;
      await requestCatalog(id, {
        errorMessage: 'No se pudo cambiar el nodo.',
        onComplete: next => {
          const unavailable = cart.filter(line => cartLineAvailability(next, line) < line.quantity);
          if (unavailable.length) {
            const names = unavailable.map(line => `“${line.product.name}”`).join(', ');
            setError(`${names} ${unavailable.length === 1 ? 'no está disponible' : 'no están disponibles'} en este nodo. Puedes cambiar de nodo o ajustar el carrito.`);
          }
        },
      });
    },
    refreshCatalog,
    refreshSession: async () => {
      setSessionLoading(true); setSessionError('');
      try { setAuthenticated(await completeLoginIfNeeded()); }
      finally { setSessionLoading(false); }
    },
  }), [authenticated, cart, catalog, error, loading, localization, refreshCatalog, requestCatalog, selectedNode, sessionError, sessionLoading]);

  return <StoreContext.Provider value={value}>{children}</StoreContext.Provider>;
}

export function useStore() {
  const value = useContext(StoreContext);
  if (!value) throw new Error('StoreProvider no está disponible.');
  return value;
}
