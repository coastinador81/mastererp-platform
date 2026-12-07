import React,{useCallback,useEffect,useRef}from'react';
import ApplicationIcon from '../ui/ApplicationIcon.jsx';
import './guided-help.css';
import {hasSeenTour,markTourSeen} from './guidedHelpState.mjs';

export default function GuidedHelp({createTour,tourKey,scope='anonymous',version=1,steps}){
 const instance=useRef(null),trigger=useRef(null),persist=useRef(true);
 const start=useCallback(()=>{
  if(!createTour||!steps?.length)return;
  const visibleSteps=steps.filter(step=>document.querySelector(step.target)?.getClientRects().length);
  if(!visibleSteps.length)return;
  persist.current=true;
  const tour=createTour({
   animate:true,allowClose:true,showProgress:true,overlayOpacity:.62,
   stagePadding:7,stageRadius:12,popoverClass:'mastererp-product-tour',
   nextBtnText:'Siguiente',prevBtnText:'Anterior',doneBtnText:'Cerrar',
   progressText:'Paso {{current}} de {{total}}',
   steps:visibleSteps.map(step=>({element:step.target,popover:{title:step.title,description:step.text,side:step.side||'bottom',align:step.align||'start'}})),
   onPopoverRender:popover=>{
    if(popover.footerButtons.querySelector('[data-tour-skip]'))return;
    const skip=document.createElement('button');skip.type='button';skip.textContent='Omitir';
    skip.dataset.tourSkip='true';skip.className='driver-popover-prev-btn mastererp-tour-skip';
    skip.addEventListener('click',()=>tour.destroy());
    popover.footerButtons.prepend(skip);
   },
   onDestroyed:()=>{
    if(persist.current&&scope)markTourSeen(localStorage,{tourKey,scope,version});
    window.setTimeout(()=>trigger.current?.focus(),0);
   }
  });
  instance.current=tour;tour.drive();
 },[createTour,scope,steps,tourKey,version]);
 useEffect(()=>{
  if(!scope)return;
  const seen=hasSeenTour(localStorage,{tourKey,scope,version});
  if(seen)return;const timer=window.setTimeout(start,450);return()=>window.clearTimeout(timer);
 },[scope,start,tourKey,version]);
 useEffect(()=>()=>{persist.current=false;instance.current?.destroy();},[]);
 return <button ref={trigger} type="button" className="ops-button secondary guided-help-trigger" onClick={start} aria-label="Abrir tour de esta pantalla"><ApplicationIcon name="help"/>Ayuda</button>;
}
