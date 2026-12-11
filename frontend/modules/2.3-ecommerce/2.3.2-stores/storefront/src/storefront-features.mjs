/** Presentation availability approved per storefront; APIs retain authorization. */
export function storefrontFeatures(domain) {
  const assistantEnabled = domain !== 'salascorreia.pt';
  return { assistantEnabled, centralAction: assistantEnabled ? 'assistant' : 'cart' };
}
