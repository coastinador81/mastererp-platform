export type Category = { slug: string; name: string; image_url?: string; parent_slug?: string | null };

export type Product = {
  id: string;
  name: string;
  description?: string;
  image_url?: string;
  brand_ref?: string;
  category_ref?: string;
  price: number;
  offer_price?: number;
  available: number;
  attributes?: { _catalog?: { model_url?: string; variants?: ProductVariant[]; original_presentation?: ProductVariant; presentation_group?: { key: string; name: string; label: string; combination?: { primary: string; secondary?: string; options: { variant_key?: string; value: string; secondary_value?: string }[] } } } };
};
export type ProductVariant = { key: string; available?: number; sale_unit?: string; label?: string; net_content?: string; sku?: string; price_delta?: number; image_url?: string | null; image_kind?: 'specific' | 'compatible_cover' | null; active?: boolean; values?: Record<string, string> };

export type StorefrontCatalog = {
  store: {
    node_id: string;
    default_node_id: string;
    nodes: {id: string; name: string}[];
    name: string;
    modules?: string[];
    configuration?: StoreConfiguration;
    branding?: { primaryColor?: string; secondaryColor?: string; logoUrl?: string; faviconUrl?: string };
  };
  categories: Category[];
  products: Product[];
};

export type PaymentMethod = 'cash' | 'pos' | 'mobile' | 'transfer' | 'stripe' | 'paypal' | `custom:${string}`;
export type ManualPaymentField = {id: string; label: string; type: 'text' | 'tel'; required: boolean};
export type CustomPaymentMethod = { id: string; name: string; instructions: string; enabled: boolean; referenceFormat?: 'numeric' | 'text'; fields?: ManualPaymentField[] };
export type PaymentRecipient = {
  name?: string;
  document: string;
  phone?: string;
  bankCode: string;
  bankName?: string;
  accountNumber?: string;
  accountHolder?: string;
};
export type InternationalBankTransfer = {schemaVersion:2;accountHolder:string;accountDetails:string;bankAddress:string;customerInformation:string;showOnConfirmation:boolean};
export type DiscoveryProfile = 'GENERAL' | 'GROCERY' | 'AUTOMOTIVE' | 'PHARMACY' | 'HARDWARE' | 'FASHION' | 'CUSTOM';
export type DiscoveryConfiguration = {
  version: 1;
  profile: DiscoveryProfile;
  homeTemplate?: 'STANDARD' | 'GROCERY_QUICK_SHOPPING';
  searchAliases?: Record<string, string[]>;
};
export type StoreConfiguration = {
  /** Proposed public read contract; Admin persistence is not implemented yet. */
  aisleHighlights?: {despensa?: {productId: string; imageUrl?: string; active: boolean; startsAt?: string; endsAt?: string}};
  localization?: { baseLocale: string; enabledLocales: string[]; messages?: Record<string, Record<string, string>> };
  customerSupport?: { whatsapp?: string | null };
  storefrontLayout?: string;
  currency?: string;
  headline?: string;
  deliveryFee?: string | number;
  exchangeRate?: { base?: string; quote?: string; rate?: number; source?: string; effectiveDate?: string; updatedAt?: string };
  payments?: Record<string, boolean>;
  paymentProviders?: Record<string, { enabled?: boolean; methods?: Record<string, boolean> }>;
  paymentDetails?: {
    mobilePayment?: PaymentRecipient | null;
    bankTransfer?: PaymentRecipient | InternationalBankTransfer | null;
    customMethods?: CustomPaymentMethod[];
  };
  discovery?: DiscoveryConfiguration;
};

export type PayerDetails = { bankCode: string; document: string; phone?: string; holder?: string };
export type CustomerPaymentMethod = PayerDetails & { method: 'mobile' | 'transfer'; updatedAt: string };

export type CartLine = { product: Product; quantity: number; variant?: ProductVariant };

/** Misma regla que ProductCard: sin presentación base, la línea usa la primera variante activa. */
export function resolveCartVariant(product: Product, variant?: ProductVariant): ProductVariant | undefined {
  if (variant?.key) return variant;
  const catalog = product.attributes?._catalog;
  if (!catalog?.variants?.length || catalog.original_presentation) return undefined;
  return catalog.variants.find(item => item.active !== false);
}

export const cartLineKey = (line: Pick<CartLine, 'product' | 'variant'>) => {
  const variant = resolveCartVariant(line.product, line.variant);
  return variant?.key ? `${line.product.id}:${variant.key}` : line.product.id;
};

/** Une líneas del mismo producto/variante (p. ej. carrito viejos con clave `id:` vs `id`). */
export function mergeCartLines(lines: CartLine[]): CartLine[] {
  const map = new Map<string, CartLine>();
  for (const line of lines) {
    if (!line?.product?.id) continue;
    const qty = Number(line.quantity) || 0;
    if (qty < 1) continue;
    const variant = resolveCartVariant(line.product, line.variant);
    const key = cartLineKey({ product: line.product, variant });
    const normalized = { ...line, quantity: qty, variant };
    const prev = map.get(key);
    map.set(key, prev
      ? { ...prev, quantity: prev.quantity + qty, product: normalized.product, variant: prev.variant ?? variant }
      : normalized);
  }
  return [...map.values()];
}
export const cartLinePrice = (line: Pick<CartLine, 'product' | 'variant'>) => {
  if (line.variant || line.product.attributes?._catalog?.variants?.length) {
    return Number(line.product.price) + Number(line.variant?.price_delta || 0);
  }
  const base = line.product.offer_price != null && line.product.offer_price < line.product.price ? line.product.offer_price : line.product.price;
  return Number(base);
};
export function saleAvailability(product: Product, variant?: ProductVariant) {
  return Math.max(0, Math.min(product.available, variant?.available ?? product.available));
}

/** Read the active node's catalog, never the cart's older product snapshot. */
export function cartLineAvailability(catalog: StorefrontCatalog | null, line: CartLine) {
  const product = catalog?.products.find(item => item.id === line.product.id);
  if (!product) return 0;
  const variants = product.attributes?._catalog?.variants ?? [];
  const variant = line.variant ? variants.find(item => item.key === line.variant?.key && item.active !== false) : undefined;
  if (line.variant && !variant || !line.variant && variants.length && !product.attributes?._catalog?.original_presentation) return 0;
  return saleAvailability(product, variant);
}

export function saleUnitLabel(variant?: ProductVariant) {
  if (variant?.sale_unit === 'BOX' || variant?.sale_unit === 'CASE') return ' por caja';
  return '';
}

export const variantImageUrl = ({product, variant}: Pick<CartLine, 'product' | 'variant'>) =>
  variant ? variant.image_url || undefined : product.image_url;
export type PhoneCountry = { country: string; callingCode: string; nameEs: string; namePt: string };
export type PhoneCountryReference = { version: string; maxAgeSeconds: number; items: PhoneCountry[] };
export type CustomerProfile = { id: string; name: string; code: string; phone: string; birthDate: string; photoUrl?: string; phoneCountry?: string | null; phoneCountries?: PhoneCountryReference };
export type CustomerAddress = { id: string; label: string; address: string; zone: string; unit?: string; reference?: string; latitude: number; longitude: number; default: boolean; version: number };
export type DeliveryMethod = {
  id: string;
  type: 'PICKUP' | 'OWN_DELIVERY' | 'EXTERNAL_CARRIER';
  name: string;
  description?: string;
  node_id: string;
  default?: boolean;
  configuration?: Record<string, unknown>;
};
export type DeliveryQuote = {
  eligible: boolean;
  fee?: number;
  currency: string;
  distance_km?: number;
  reason?: string;
  method_id: string;
};
export type CustomerOrder = {
  id: string;
  number: string;
  status: string;
  currency: string;
  total: number;
  delivery_fee?: number;
  created_at: string;
  updated_at?: string;
  delivery: Record<string, unknown>;
  payment?: Record<string, unknown>;
  items: { id: string; product_id?: string; name: string; quantity: number; unit_price: number; subtotal: number }[];
};
