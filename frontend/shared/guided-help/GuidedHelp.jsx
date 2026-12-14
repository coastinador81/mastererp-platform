import React,{useCallback,useEffect,useRef}from'react';
import ApplicationIcon from '../ui/ApplicationIcon.jsx';
import './guided-help.css';
import {hasSeenTour,markTourSeen} from './guidedHelpState.mjs';

export default function GuidedHelp({createTour,tourKey,scope='anonymous',version=1,steps}){
 const instance=useRef(null),trigger=useRef(null),persist=useRef(true);
 const start=useCallback(()=>{
  if(instance.current||!createTour||!steps?.length)return;
  const visibleSteps=steps.filter(step=>document.querySelector(step.target)?.getClientRects().length);
  if(!visibleSteps.length)return;
  persist.current=true;
  const tour=createTour({
   animate:!window.matchMedia('(prefers-reduced-motion: reduce)').matches,
   allowClose:true,allowKeyboardControl:true,disableActiveInteraction:true,
   showProgress:true,overlayOpacity:.62,
   stagePadding:7,stageRadius:12,popoverClass:'mastererp-product-tour',
   nextBtnText:'Siguiente',prevBtnText:'Anterior',doneBtnText:'Cerrar',
   progressText:'Paso {{current}} de {{total}}',
   steps:visibleSteps.map(step=>({element:step.target,popover:{title:step.title,description:step.text,side:step.side||'bottom',align:step.align||'start'}})),
   onPopoverRender:popover=>{
    popover.closeButton.setAttribute('aria-label','Cerrar ayuda');
    if(popover.footerButtons.querySelector('[data-tour-skip]'))return;
    const skip=document.createElement('button');skip.type='button';skip.textContent='Omitir';
    skip.dataset.tourSkip='true';skip.className='driver-popover-prev-btn mastererp-tour-skip';
    skip.addEventListener('click',()=>tour.destroy());
    popover.footerButtons.prepend(skip);
   },
   onDestroyed:()=>{
    instance.current=null;
    if(!persist.current)return;
    if(scope)markTourSeen(window,{tourKey,scope,version});
    const button=trigger.current;
    window.setTimeout(()=>{
     if(!instance.current&&button?.isConnected)button.focus({preventScroll:true});
    },0);
   }
  });
  instance.current=tour;tour.drive();
 },[createTour,scope,steps,tourKey,version]);
 useEffect(()=>{
  if(!scope)return;
  const options={tourKey,scope,version};
  if(hasSeenTour(window,options))return;
  const timer=window.setTimeout(()=>{
   if(!hasSeenTour(window,options))start();
  },450);
  return()=>window.clearTimeout(timer);
 },[scope,start,tourKey,version]);
 useEffect(()=>()=>{persist.current=false;instance.current?.destroy();},[scope,tourKey,version]);
 return <button ref={trigger} type="button" className="ops-button secondary guided-help-trigger" onClick={start} aria-label="Abrir tour de esta pantalla"><ApplicationIcon name="help"/>Ayuda</button>;
}
