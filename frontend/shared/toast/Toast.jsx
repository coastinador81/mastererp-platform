import React,{useEffect}from'react';
import {createPortal} from 'react-dom';
import './toast.css';
import{readableMessage}from'./toastMessage.mjs';

const presentation={
  success:{title:'Listo',symbol:'↓'},
  error:{title:'No se pudo completar',symbol:'!'},
  info:{title:'Información',symbol:'i'},
};

export default function Toast({message,tone='error',onClose,duration=10000}){
  useEffect(()=>{
    if(!message||!onClose||duration<=0)return undefined;
    const timer=window.setTimeout(onClose,duration);
    return()=>window.clearTimeout(timer);
  },[message,onClose,duration]);
  if(!message||typeof document==='undefined')return null;
  const view=presentation[tone]||presentation.info;
  // A workspace may establish a clipped/translated containing block. Keep
  // feedback in the viewport rather than inside that scrolling panel.
  return createPortal(<div className={`shared-toast shared-toast-${tone}`} role={tone==='error'?'alert':'status'} aria-live={tone==='error'?'assertive':'polite'}>
    <span className="shared-toast-icon" aria-hidden="true">{view.symbol}</span>
    <span className="shared-toast-content"><strong>{view.title}</strong><span>{readableMessage(message)}</span></span>
    <button className="shared-toast-close" type="button" onClick={onClose} aria-label="Cerrar notificación">×</button>
  </div>,document.body);
}
