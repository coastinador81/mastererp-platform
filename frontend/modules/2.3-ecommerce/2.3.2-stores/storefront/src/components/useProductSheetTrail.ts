import { useCallback, useRef, useState } from 'react';
import { rememberProductVisit, previousProductVisit } from '../product-sheet-history.mjs';
import { useCanDismiss, usePreventRemove, useRouter } from 'expo-router';

export type ProductSheetView = {
  scrollOffset: number; activeImage: number; quantity: number;
  descriptionExpanded: boolean; expandedSections: string[]; recommendationsOffset: number;
};
type Visit = { id: string; presentation?: string; view: ProductSheetView };
const emptyView = (): ProductSheetView => ({ scrollOffset:0, activeImage:0, quantity:1, descriptionExpanded:false, expandedSections:[], recommendationsOffset:0 });

/** Local trail in one modal route; setParams never pushes another product modal. */
export function useProductSheetTrail(id: string, presentation: string | undefined, enabled: boolean) {
  const router=useRouter(), canDismiss=useCanDismiss();
  const [zoomOpen,setZoomOpen]=useState(false);
  const openZoom=useCallback(()=>setZoomOpen(true),[]);
  const closeZoom=useCallback(()=>setZoomOpen(false),[]);
  const [animateEntrance,setAnimateEntrance]=useState(true);
  const [trail,setTrail]=useState<Visit[]>([]);
  const [initialView,setInitialView]=useState<ProductSheetView>(emptyView);
  const current=useRef<Visit>({id,presentation,view:emptyView()});
  const remember=useCallback((patch:Partial<ProductSheetView>)=>{
    if(current.current.id===id) current.current={id,presentation,view:{...current.current.view,...patch}};
  },[id,presentation]);
  const open=useCallback((nextId:string,nextPresentation?:string)=>{
    setAnimateEntrance(false);
    const previous={id,presentation,view:{...current.current.view}};
    setTrail(items=>rememberProductVisit(items,previous));
    const next=emptyView();
    current.current={id:nextId,presentation:nextPresentation,view:next};
    setInitialView(next);
    router.setParams({id:nextId,presentation:nextPresentation || '',related:'1'});
  },[id,presentation,router]);
  const back=useCallback(()=>{
    if(zoomOpen){setZoomOpen(false);return;}
    const {previous,remaining}=previousProductVisit(trail);
    if(!previous){if(canDismiss)router.dismiss();else router.replace('/');return;}
    setAnimateEntrance(false);
    setTrail(remaining);
    current.current=previous;
    setInitialView(previous.view);
    router.setParams({id:previous.id,presentation:previous.presentation || '',related:''});
  },[trail,canDismiss,router,zoomOpen]);
  // Header, native Back and the browser use the same trail while it contains visits.
  usePreventRemove(enabled && (trail.length>0 || zoomOpen),()=>back());
  return {animateEntrance,initialView,remember,open,back,zoomOpen,openZoom,closeZoom};
}
