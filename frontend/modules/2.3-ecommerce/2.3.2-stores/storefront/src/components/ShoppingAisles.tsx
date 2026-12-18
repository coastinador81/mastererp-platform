import { useEffect, useLayoutEffect, useMemo, useRef, type CSSProperties, type ReactNode } from 'react';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { useStore } from '../store/StoreProvider';
import { useBrand } from '../brand';
import { shoppingAisles } from '../shopping-aisles.mjs';
import { aisleBanners } from '../aisle-banners';
import { subcategoryBanners } from '../subcategory-banners';
import { ProductCard } from './ProductCard';
import { PantryHero } from './PantryHero';
import { isTumandaitoStore } from './StoreWordmark';
import { ProductImage } from './ProductImage';
import { useReducedMotion } from './useReducedMotion';
import type { Product } from '../types';
import './shopping-aisles.css';

/** La portada existente se conserva en Principal; los pasillos organizan el catálogo web. */
export function ShoppingAisles({ children }: { children: ReactNode }) {
  const { catalog } = useStore();
  return catalog ? <Aisles key={catalog.store.node_id} principal={children} /> : children;
}
function Aisles({ principal }: { principal: ReactNode }) {
  const { catalog } = useStore();
  const brand = useBrand();
  const router = useRouter();
  const { pasillo, subcategoria } = useLocalSearchParams<{pasillo?: string; subcategoria?: string}>();
  const reduced = useReducedMotion();
  const groups = useMemo(() => catalog ? shoppingAisles(catalog) : [], [catalog]);
  const tabs = [{id: 'principal', name: 'Principal'}, ...groups];
  const principalIndex = 0;
  const found = tabs.findIndex(tab => tab.id === pasillo);
  const index = found < 0 ? principalIndex : found;
  const pager = useRef<HTMLDivElement>(null);
  const current = useRef(index);
  const timeout = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  useEffect(() => { current.current = index; }, [index]);
  useLayoutEffect(() => {
    const element = pager.current;
    if (!element) return;
    element.scrollTo({left: current.current * element.clientWidth, behavior: 'instant'});
    const resize = new ResizeObserver(() => element.scrollTo({left: current.current * element.clientWidth, behavior: 'instant'}));
    resize.observe(element);
    return () => { resize.disconnect(); clearTimeout(timeout.current); };
  }, []);
  useEffect(() => {
    const element = pager.current;
    element?.scrollTo({left: index * element.clientWidth, behavior: reduced ? 'instant' : 'smooth'});
  }, [index, reduced]);
  useEffect(() => {
    const active = groups[index - 1];
    if (!subcategoria || !active?.sections.some(section => section.slug === subcategoria)) return;
    const frame = requestAnimationFrame(() => scrollToCategory(subcategoria, reduced));
    return () => cancelAnimationFrame(frame);
  }, [subcategoria, index, groups, reduced]);
  function select(next: number, focus = false) {
    const safe = Math.max(0, Math.min(tabs.length - 1, next));
    router.setParams({pasillo: tabs[safe].id, subcategoria: undefined});
    if (focus) document.getElementById(`shopping-tab-${safe}`)?.focus();
  }
  return <div className={`shopping-aisles${index === 1 && isTumandaitoStore(catalog?.store.name || '') ? ' shopping-aisles--pantry' : ''}`} style={{'--aisle-primary':brand.primary, '--aisle-on-primary':brand.onPrimary,
    '--aisle-secondary':brand.secondary, '--aisle-on-secondary':brand.onSecondary, '--aisle-soft':brand.primarySoft, '--aisle-ink':brand.primaryInk} as CSSProperties}>
    <nav className="shopping-aisles-navigation" aria-label="Navegación de pasillos">
      <button className="shopping-aisle-arrow" disabled={index === 0} onClick={() => select(index - 1)} aria-label="Pasillo anterior">‹</button>
      <div className="shopping-aisle-tabs" role="tablist" aria-label="Pasillos" onKeyDown={event => {
        const next = event.key === 'ArrowRight' ? index + 1 : event.key === 'ArrowLeft' ? index - 1 : event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length - 1 : null;
        if (next !== null) {event.preventDefault(); select(next, true);}
      }}>{tabs.map((tab, number) => <button key={tab.id} id={`shopping-tab-${number}`} role="tab" aria-selected={number === index}
        aria-controls={`shopping-panel-${number}`} tabIndex={number === index ? 0 : -1} onClick={() => select(number)}>{tab.name}</button>)}</div>
      <button className="shopping-aisle-arrow" disabled={index === tabs.length - 1} onClick={() => select(index + 1)} aria-label="Pasillo siguiente">›</button>
    </nav>
    <div className="shopping-aisle-pager" ref={pager} onScroll={event => {
      if (event.target !== event.currentTarget) return;
      clearTimeout(timeout.current);
      timeout.current = setTimeout(() => {
        const element = pager.current;
        if (!element || element.clientWidth === 0) return;
        const next = Math.max(0, Math.min(tabs.length - 1, Math.round(element.scrollLeft / element.clientWidth)));
        if (next !== current.current) select(next);
      }, 180);
    }}>
      <section id={`shopping-panel-${principalIndex}`} className="shopping-principal" role="tabpanel" aria-labelledby={`shopping-tab-${principalIndex}`} inert={index !== principalIndex}>
        {principal}
      </section>
      {groups.map((group, offset) => <section key={group.id} id={`shopping-panel-${offset + principalIndex + 1}`} className="shopping-aisle-panel"
        role="tabpanel" aria-labelledby={`shopping-tab-${offset + principalIndex + 1}`} inert={index !== offset + principalIndex + 1}>
        <Banner pantryProducts={group.id === 'despensa' && isTumandaitoStore(catalog?.store.name || '') ? group.products : undefined} variant="hero" alternate={offset % 2 === 1} eyebrow={`Pasillo ${String(offset + 1).padStart(2, '0')}`} title={group.name} photo={aisleBanners[group.id]}
          navigation={<nav className="shopping-banner-links" aria-label={`Subcategorías de ${group.name}`}>
            {group.sections.map(section => <a key={section.slug}
              href={`/?pasillo=${encodeURIComponent(group.id)}&subcategoria=${encodeURIComponent(section.slug)}`}
              aria-current={subcategoria === section.slug ? 'location' : undefined}
              onClick={event => {
                if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
                event.preventDefault();
                scrollToCategory(section.slug, reduced);
                if (subcategoria !== section.slug) router.setParams({subcategoria:section.slug});
              }}><span>{section.name}</span><span aria-hidden="true">›</span></a>)}
          </nav>} />
        <Products title="Destacados del pasillo" products={group.products.filter(product => product.available > 0).slice(0, 4)} />
        {group.sections.map((category, categoryIndex) => <div className="shopping-category" key={category.slug} id={`shopping-category-${category.slug}`} role="region" aria-label={category.name} tabIndex={-1}>
          <Banner alternate={categoryIndex % 2 === 1} eyebrow="Explora esta categoría" title={category.name} photo={subcategoryBanners[category.slug]} image={category.image_url || category.products.find(product => product.image_url)?.image_url} />
          <Products title={`Productos de ${category.name}`} products={category.products} />
          {!category.products.length && <p className="shopping-aisle-empty">Todavía no hay productos disponibles en {category.name.toLocaleLowerCase()}.</p>}
        </div>)}
        {!group.products.length && <p className="shopping-aisle-empty">Todavía no hay productos de este pasillo disponibles en el catálogo del nodo.</p>}
      </section>)}
    </div>
    <span className="shopping-aisle-announcement" aria-live="polite">{tabs[index].name}</span>
  </div>;
}
function Banner({title, eyebrow, image, photo, description, navigation, pantryProducts, alternate = false, variant = 'category'}: {
  title:string; eyebrow:string; image?:string; photo?:string; description?:string; navigation?:ReactNode; pantryProducts?:Product[]; alternate?:boolean; variant?:'hero'|'category';
}) {
  if (pantryProducts) return <PantryHero products={pantryProducts} navigation={navigation} />;
  if (photo) return <div className={`shopping-aisle-banner shopping-aisle-banner--photographic${variant === 'category' ? ' shopping-aisle-banner--subcategory shopping-aisle-banner--brand-category' : ' shopping-aisle-banner--with-links'}${alternate ? ' shopping-aisle-banner--alternate' : ''}`}>
    <img className="shopping-banner-photo" src={photo} alt="" loading="lazy" decoding="async" draggable={false}
      onDragStart={event => event.preventDefault()} onError={event => { event.currentTarget.style.visibility = 'hidden'; }} />
    <div className="shopping-banner-photo-shade" aria-hidden="true" />
    <div className="shopping-banner-copy">
      <span className="shopping-banner-eyebrow"><i aria-hidden="true" />{eyebrow}</span>
      <h2>{title}</h2>
      {description && <p>{description}</p>}
      {navigation}
      {variant === 'hero' && !navigation && <span className="shopping-banner-rule" aria-hidden="true" />}
    </div>
  </div>;
  return <div className={`shopping-aisle-banner shopping-aisle-banner--${variant}`}>
    <div className="shopping-banner-copy">
      <span className="shopping-banner-eyebrow"><i aria-hidden="true" />{eyebrow}</span>
      <h2>{title}</h2>
      {description && <p>{description}</p>}
      {navigation}
      {variant === 'hero' && !navigation && <span className="shopping-banner-rule" aria-hidden="true" />}
    </div>
    <div className={`shopping-banner-art${image ? ' shopping-banner-art--product' : ''}`} aria-hidden="true">
      <span className="shopping-banner-orbit" />
      <div className="shopping-banner-image">
        {image ? <ProductImage uri={image} style={{width:'100%',height:'100%'}} resizeMode="contain" /> :
          <svg viewBox="0 0 64 64" fill="none" focusable="false">
            <path d="M16 24h32l4 31H12l4-31Z" />
            <path d="M24 26V18a8 8 0 0 1 16 0v8M26 38c5 6 13 6 18 0" />
          </svg>}
      </div>
    </div>
  </div>;
}
function Products({title, products}: {title:string; products:Product[]}) {
  if (!products.length) return null;
  return <div className="shopping-aisle-products"><h3>{title}</h3><div>{products.map(product => <ProductCard key={product.id} product={product} width="100%" compact />)}</div></div>;
}


/** Scroll only the vertical aisle, never its horizontal pager or the document. */
function scrollToCategory(slug: string, reduced: boolean) {
  const target = document.getElementById(`shopping-category-${slug}`);
  const panel = target?.closest<HTMLElement>('.shopping-aisle-panel');
  if (!target || !panel) return;
  const top = panel.scrollTop + target.getBoundingClientRect().top - panel.getBoundingClientRect().top - 8;
  panel.scrollTo({top:Math.max(0, top), behavior:reduced ? 'instant' : 'smooth'});
  target.focus({preventScroll:true});
}
