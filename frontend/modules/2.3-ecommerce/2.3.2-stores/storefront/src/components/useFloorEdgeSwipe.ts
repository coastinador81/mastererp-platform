import { useEffect, type ComponentRef, type RefObject } from 'react';
import { View } from 'react-native';
import { useRouter } from 'expo-router';
import { shoppingFloors } from './ShoppingFloors';
type Root = RefObject<ComponentRef<typeof View> | null>;
/** Reserve vertical gestures in the logo and lower navigation; content keeps native scroll. */
export function useFloorEdgeSwipe(enabled: boolean, level: string | undefined, header: Root, content: Root, nav: Root) {
  const router = useRouter();
  useEffect(() => {
    if (!enabled) return;
    const top = header.current as unknown as HTMLElement | null;
    const body = content.current as unknown as HTMLElement | null;
    const bottom = nav.current as unknown as HTMLElement | null;
    const root = body?.parentElement;
    if (!top || !root) return;
    const zones = [top, bottom || body].filter((node): node is HTMLElement => Boolean(node));
    const styles = zones.map(node => ({node, value:node.style.getPropertyValue('touch-action'), priority:node.style.getPropertyPriority('touch-action')}));
    // The content fallback is used only on mock restaurant floors (no real catalog).
    for (const {node} of styles) node.style.setProperty('touch-action','pan-x','important');
    let start: {id:number;x:number;y:number;direction:number} | null = null;
    let suppressUntil = 0;
    const begin = (event: globalThis.TouchEvent) => {
      start = null;
      if (event.touches.length !== 1 || event.target instanceof Element && event.target.closest('[data-product-drag-surface],input,textarea,[role="scrollbar"]')) return;
      const touch = event.touches[0], box = root.getBoundingClientRect(), headerBox = top.getBoundingClientRect();
      const x = touch.clientX-box.left;
      if (x < box.width*.06 || x > box.width*.94) return;
      const inLogo = touch.clientY >= headerBox.top && touch.clientY <= headerBox.bottom+28;
      const navBox = bottom?.getBoundingClientRect();
      const inBottom = touch.clientY >= (navBox ? navBox.top-32 : box.bottom-88) && touch.clientY <= box.bottom;
      if (inLogo || inBottom) start = {id:touch.identifier,x:touch.clientX,y:touch.clientY,direction:inLogo?-1:1};
    };
    const movement = (touch: Touch) => start ? {dx:touch.clientX-start.x,dy:touch.clientY-start.y} : null;
    const deliberate = (dx:number,dy:number) => Boolean(start && Math.abs(dy)>8 && Math.abs(dy)>Math.abs(dx)*1.25 && (start.direction===-1?dy>0:dy<0));
    const move = (event: globalThis.TouchEvent) => {
      if (!start || event.touches.length!==1) {start=null;return;}
      const touch=Array.from(event.touches).find(item=>item.identifier===start?.id);
      const delta=touch && movement(touch);
      if (delta && deliberate(delta.dx,delta.dy)) {if(event.cancelable)event.preventDefault();event.stopPropagation();}
    };
    const end = (event: globalThis.TouchEvent) => {
      const current=start, touch=Array.from(event.changedTouches).find(item=>item.identifier===current?.id);
      const delta=touch && movement(touch);
      if(current && delta && deliberate(delta.dx,delta.dy) && Math.abs(delta.dy)>=44) {
        if(event.cancelable)event.preventDefault();event.stopPropagation();suppressUntil=Date.now()+700;
        const found=shoppingFloors.findIndex(floor=>floor.id===level), index=found<0?2:found;
        const next=index+current.direction;
        if(next>=0 && next<shoppingFloors.length)router.setParams({nivel:shoppingFloors[next].id});
      }
      start=null;
    };
    const cancel=()=>{start=null;};
    const click=(event:MouseEvent)=>{if(Date.now()<suppressUntil){event.preventDefault();event.stopPropagation();}};
    root.addEventListener('touchstart',begin,{capture:true,passive:true});
    root.addEventListener('touchmove',move,{capture:true,passive:false});
    root.addEventListener('touchend',end,{capture:true,passive:false});
    root.addEventListener('touchcancel',cancel,true);root.addEventListener('click',click,true);
    return ()=>{
      root.removeEventListener('touchstart',begin,true);root.removeEventListener('touchmove',move,true);
      root.removeEventListener('touchend',end,true);root.removeEventListener('touchcancel',cancel,true);root.removeEventListener('click',click,true);
      for(const {node,value,priority} of styles){if(value)node.style.setProperty('touch-action',value,priority);else node.style.removeProperty('touch-action');}
    };
  },[enabled,level,header,content,nav,router]);
}
