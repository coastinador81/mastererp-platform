import React,{useEffect,useRef,useState}from'react';
import ApplicationIcon from '../ui/ApplicationIcon.jsx';
import './guided-help.css';

export default function GuidedHelp({storageKey,title,description,steps,action}){
 const trigger=useRef(null),dialog=useRef(null);
 const[open,setOpen]=useState(()=>{try{return localStorage.getItem(`mastererp.guide.${storageKey}`)!=='seen';}catch{return false;}});
 const close=()=>{setOpen(false);try{localStorage.setItem(`mastererp.guide.${storageKey}`,'seen');}catch{};window.setTimeout(()=>trigger.current?.focus(),0);};
 useEffect(()=>{if(!open)return;dialog.current?.focus();const escape=e=>{if(e.key==='Escape')close();};window.addEventListener('keydown',escape);return()=>window.removeEventListener('keydown',escape);},[open]);
 return <><button ref={trigger} type="button" className="ops-button secondary guided-help-trigger" onClick={()=>setOpen(true)} aria-haspopup="dialog"><ApplicationIcon name="help"/>Ayuda</button>{open?<div className="guided-help-backdrop" onMouseDown={e=>{if(e.target===e.currentTarget)close();}}><section ref={dialog} className="guided-help-dialog" role="dialog" aria-modal="true" aria-labelledby={`${storageKey}-title`} tabIndex="-1"><header><span className="guided-help-symbol"><ApplicationIcon name="help"/></span><div><small>GUÍA RÁPIDA</small><h2 id={`${storageKey}-title`}>{title}</h2><p>{description}</p></div><button type="button" onClick={close} aria-label="Cerrar guía">×</button></header><ol>{steps.map((step,index)=><li key={step.title}><span>{index+1}</span><div><strong>{step.title}</strong><p>{step.text}</p></div></li>)}</ol><footer>{action}{<button type="button" className="ops-button primary" onClick={close}>Entendido</button>}</footer></section></div>:null}</>;
}
