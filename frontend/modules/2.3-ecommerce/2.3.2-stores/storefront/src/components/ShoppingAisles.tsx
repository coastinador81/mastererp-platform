import { useEffect, useMemo, useRef, type CSSProperties, type ReactNode } from 'react';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { useStore } from '../store/StoreProvider';
import { useBrand } from '../brand';
import { shoppingAisles } from '../shopping-aisles.mjs';
import { ProductCard } from './ProductCard';
import { ProductImage } from './ProductImage';
import { useReducedMotion } from './useReducedMotion';
import type { Product } from '../types';
import './shopping-aisles.css';

/** La portada existente se monta íntegra en Principal, no se reconstruye. Sólo web local. */
export function ShoppingAisles({ children }: { children: ReactNode }) {
  const { catalog } = useStore();
  return catalog ? <Aisles key={catalog.store.node_id} principal={children} /> : children;
}
function Aisles({ principal }: { principal: ReactNode }) {
  const { catalog } = useStore();
  const brand = useBrand();
  const router = useRouter();
  const { pasillo } = useLocalSearchParams<{pasillo?: string}>();
  const reduced = useReducedMotion();
  const groups = useMemo(() => catalog ? shoppingAisles(catalog) : [], [catalog]);
  const tabs = [{id: 'principal', name: 'Principal'}, ...groups];
  const index = Math.max(0, tabs.findIndex(tab => tab.id === pasillo));
  const pager = useRef<HTMLDivElement>(null);
  const current = useRef(index);
  const timeout = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  useEffect(() => { current.current = index; }, [index]);
  useEffect(() => {
    const element = pager.current;
    if (!element) return;
    const resize = new ResizeObserver(() => element.scrollTo({left: current.current * element.clientWidth, behavior: 'instant'}));
    resize.observe(element);
    return () => { resize.disconnect(); clearTimeout(timeout.current); };
  }, []);
  useEffect(() => {
    const element = pager.current;
    element?.scrollTo({left: index * element.clientWidth, behavior: reduced ? 'instant' : 'smooth'});
  }, [index, reduced]);
  function select(next: number, focus = false) {
    const safe = Math.max(0, Math.min(tabs.length - 1, next));
    router.setParams({pasillo: tabs[safe].id});
    if (focus) document.getElementById(`shopping-tab-${safe}`)?.focus();
  }
  return <div className="shopping-aisles" style={{'--aisle-primary':brand.primary, '--aisle-on-primary':brand.onPrimary,
    '--aisle-soft':brand.primarySoft, '--aisle-ink':brand.primaryInk} as CSSProperties}>
    <nav className="shopping-aisles-navigation" aria-label="Navegación de pasillos">
      <button className="shopping-aisle-arrow" disabled={index === 0} onClick={() => select(index - 1)} aria-label="Pasillo anterior">‹</button>
      <div className="shopping-aisle-tabs" role="tablist" aria-label="Pasillos" onKeyDown={event => {
        const next = event.key === 'ArrowRight' ? index + 1 : event.key === 'ArrowLeft' ? index - 1 : event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length - 1 : null;
        if (next !== null) {event.preventDefault(); select(next, true);}
      }}>{tabs.map((tab, number) => <button key={tab.id} id={`shopping-tab-${number}`} role="tab" aria-selected={number === index}
        aria-controls={`shopping-panel-${number}`} tabIndex={number === index ? 0 : -1} onClick={() => select(number)}>{tab.name}</button>)}</div>
      <button className="shopping-aisle-arrow" disabled={index === tabs.length - 1} onClick={() => select(index + 1)} aria-label="Pasillo siguiente">›</button>
    </nav>
    <div className="shopping-aisle-pager" ref={pager} onScroll={() => {
      clearTimeout(timeout.current);
      timeout.current = setTimeout(() => {
        const element = pager.current;
        if (!element || element.clientWidth === 0) return;
        const next = Math.max(0, Math.min(tabs.length - 1, Math.round(element.scrollLeft / element.clientWidth)));
        if (next !== current.current) select(next);
      }, 180);
    }}>
      <section id="shopping-panel-0" className="shopping-principal" role="tabpanel" aria-labelledby="shopping-tab-0" inert={index !== 0}>
        {principal}
      </section>
      {groups.map((group, offset) => <section key={group.id} id={`shopping-panel-${offset + 1}`} className="shopping-aisle-panel"
        role="tabpanel" aria-labelledby={`shopping-tab-${offset + 1}`} inert={index !== offset + 1}>
        <Banner eyebrow={`Pasillo ${offset + 1}`} title={group.name} image={group.products.find(product => product.image_url)?.image_url}
          description={`Descubre los productos de ${group.name.toLocaleLowerCase()} disponibles en tu nodo.`} />
        <Products title="Destacados del pasillo" products={group.products.filter(product => product.available > 0).slice(0, 4)} />
        {group.sections.map(category => <div className="shopping-category" key={category.slug}>
          <Banner eyebrow="Explora esta categoría" title={category.name} image={category.image_url || category.products.find(product => product.image_url)?.image_url} />
          <Products title={`Productos de ${category.name}`} products={category.products} />
        </div>)}
        {!group.sections.length && <p className="shopping-aisle-empty">Todavía no hay productos de este pasillo disponibles en el catálogo del nodo.</p>}
      </section>)}
    </div>
    <span className="shopping-aisle-announcement" aria-live="polite">{tabs[index].name}</span>
  </div>;
}
function Banner({title, eyebrow, image, description}: {title:string; eyebrow:string; image?:string; description?:string}) {
  return <div className="shopping-aisle-banner"><div><span>{eyebrow}</span><h2>{title}</h2>{description && <p>{description}</p>}</div>
    {image && <ProductImage uri={image} style={{width:90,height:100}} resizeMode="contain" />}</div>;
}
function Products({title, products}: {title:string; products:Product[]}) {
  if (!products.length) return null;
  return <div className="shopping-aisle-products"><h3>{title}</h3><div>{products.map(product => <ProductCard key={product.id} product={product} width="100%" compact />)}</div></div>;
}
