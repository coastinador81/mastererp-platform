import { useRef, type ReactNode, type TouchEvent } from 'react';
import { useLocalSearchParams, useRouter } from 'expo-router';
import './shopping-floors.css';

export const shoppingFloors = [
  {id:'piso-2', name:'Piso 2', shop:'Tu Mandaito', title:'Más de Tu Mandaito', copy:'Espacio reservado para una nueva selección de la tienda.'},
  {id:'piso-1', name:'Piso 1', shop:'Tu Mandaito', title:'Descubre otro piso', copy:'Una nueva planta de Tu Mandaito. Su surtido está pendiente de definir.'},
  {id:'principal', name:'Planta principal', shop:'Tu Mandaito', title:'', copy:''},
  {id:'sotano-1', name:'Sótano 1', shop:'La Mesa · Para llevar', title:'Algo rico para llevar', copy:'Restaurante de muestra: platos preparados y comida para llevar.'},
  {id:'sotano-2', name:'Sótano 2', shop:'Pausa · Café y comida', title:'Haz una pausa', copy:'Comercio de muestra: café, bocados y comida para llevar.'},
];
export function ShoppingFloors({children}: {children: ReactNode}) {
  const {nivel} = useLocalSearchParams<{nivel?: string}>();
  const router = useRouter();
  const found = shoppingFloors.findIndex(floor => floor.id === nivel);
  const index = found < 0 ? 2 : found;
  const floor = shoppingFloors[index];
  const gesture = useRef<{x:number;y:number;top:boolean;bottom:boolean} | null>(null);
  function begin(event: TouchEvent<HTMLDivElement>) {
    gesture.current = null;
    if (event.touches.length !== 1 || !(event.target instanceof Element) ||
      event.target.closest('[data-product-drag-surface],button,a,input,textarea,[role="scrollbar"]')) return;
    let element: Element | null = event.target;
    let scroll: HTMLElement | null = null;
    while (element && event.currentTarget.contains(element)) {
      if (element instanceof HTMLElement && /auto|scroll/.test(getComputedStyle(element).overflowY) && element.scrollHeight > element.clientHeight + 2) {scroll = element; break;}
      if (element === event.currentTarget) break;
      element = element.parentElement;
    }
    const touch = event.touches[0];
    gesture.current = {x:touch.clientX,y:touch.clientY,top:!scroll || scroll.scrollTop <= 1,
      bottom:!scroll || scroll.scrollTop + scroll.clientHeight >= scroll.scrollHeight - 2};
  }
  function finish(event: TouchEvent<HTMLDivElement>) {
    const start = gesture.current; gesture.current = null;
    if (!start || !event.changedTouches[0]) return;
    const touch = event.changedTouches[0], dy = touch.clientY-start.y, dx=touch.clientX-start.x;
    if (Math.abs(dy)<90 || Math.abs(dy)<Math.abs(dx)*1.5) return;
    // A deliberate upward swipe at the end ascends; downward at the start descends.
    const next = dy < 0 && start.bottom ? index-1 : dy > 0 && start.top ? index+1 : index;
    if (next >= 0 && next < shoppingFloors.length && next !== index) router.setParams({nivel:shoppingFloors[next].id});
  }
  return <div className="shopping-floors" onTouchStart={begin} onTouchEnd={finish} onTouchCancel={()=>{gesture.current=null;}}>
    {index===2 ? children : <section className={`shopping-floor-content ${index>2?'shopping-floor-food':''}`} key={floor.id}>
      <span className="shopping-floor-label">{floor.name} · Vista de muestra</span><h2>{floor.title}</h2><p>{floor.copy}</p>
      <div className="shopping-floor-art" aria-hidden="true">{index>2?'♨':'↑'}</div>
      <p>{index>2?'Sin pedidos, precios ni conexión con restaurantes.':'Sin productos ni operaciones nuevas. El catálogo actual sigue en la planta principal.'}</p>
    </section>}
    <nav className="shopping-floor-controls" aria-label="Cambiar de piso">
      <button disabled={index===0} onClick={()=>router.setParams({nivel:shoppingFloors[index-1].id})} aria-label={index>0?`Subir a ${shoppingFloors[index-1].name}`:'Último piso'}>↑</button>
      <span aria-live="polite">{floor.name}</span>
      <button disabled={index===shoppingFloors.length-1} onClick={()=>router.setParams({nivel:shoppingFloors[index+1].id})} aria-label={index<shoppingFloors.length-1?`Bajar a ${shoppingFloors[index+1].name}`:'Último sótano'}>↓</button>
    </nav>
  </div>;
}
