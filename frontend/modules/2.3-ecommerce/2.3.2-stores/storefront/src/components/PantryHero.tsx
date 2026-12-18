import { useEffect, useState, type ReactNode } from 'react';
import type { Product } from '../types';
import { useStore } from '../store/StoreProvider';
import { resolvePantryHighlight } from '../pantry-highlight.mjs';
import { webImageUri } from '../web-image-uri.mjs';
import { ProductCard } from './ProductCard';
import './pantry-hero.css';
const reference = webImageUri(require('../../assets/aisles/despensa-tumandaito-blue-v2.png'));

/** Supplied artwork with a separate, genuinely purchasable catalog product. */
export function PantryHero({products, navigation}: {products:Product[];navigation:ReactNode}) {
  const {catalog}=useStore();
  const [now,setNow]=useState(Date.now);
  const configuration=catalog?.store.configuration?.aisleHighlights?.despensa;
  useEffect(()=>{
    const refresh=()=>setNow(Date.now());
    const initial=setTimeout(refresh,0);
    const timer=setInterval(refresh,1000);
    return ()=>{clearTimeout(initial);clearInterval(timer);};
  },[configuration]);
  if(!catalog)return null;
  const product=resolvePantryHighlight(catalog,products,now);
  return <div className="pantry-hero" aria-label="Pasillo principal: Víveres y Despensa">
    <div className="pantry-hero-artwork">
      <img className="pantry-hero-reference" src={reference} alt="Víveres y Despensa"
        draggable={false} decoding="async" />
      <div className="pantry-hero-categories">{navigation}</div>
      <div className="pantry-hero-live-product">{product ?
        <ProductCard key={`${catalog.store.node_id}:${product.id}`} product={product} width="100%" banner /> :
        <p className="pantry-hero-empty" role="status">Sin producto disponible en este nodo.</p>}
      </div>
    </div>
  </div>;
}
