// Official Platform source. The Agent Center static asset is generated from this file.
export const MODULES=Object.freeze([
 {id:'uonify',name:'Chat principal',color:'blue',icon:'chat',href:'https://dev.uonify.com/'},
 {id:'finance',name:'Finanzas',color:'blue',icon:'finance',href:'https://finanzas-dev.uonify.com/'},
 {id:'argos',name:'Argos',color:'teal',icon:'argos',href:'https://argos-dev.uonify.com/'},
 {id:'ecommerce',name:'Ecommerce',color:'violet',icon:'sales',href:'https://ecom-dev.uonify.com/'},
 {id:'inventory',name:'Inventario',color:'teal',icon:'inventory',href:'https://inventario-dev.uonify.com/'},
 {id:'transport',name:'Transportes',color:'rose',icon:'transport',href:'https://transporte-dev.uonify.com/'},
 {id:'crm',name:'CRM',color:'rose',icon:'people'},
 {id:'marketing',name:'Marketing',color:'orange',icon:'marketing'},
 {id:'services',name:'Servicios',color:'teal',icon:'services'},
 {id:'agents',name:'Centro de Agentes',color:'violet',icon:'agents',href:'https://agentes-dev.uonify.com/'},
 {id:'nexus',name:'Nexus',color:'blue',icon:'nexus',href:'https://nexus-dev.uonify.com/'},
 {id:'studio',name:'Estudio',color:'slate',icon:'studio'},
 {id:'productivity',name:'Productividad',color:'indigo',icon:'productivity'},
 {id:'pos',name:'Punto de venta',color:'orange',icon:'pos'},
].map(Object.freeze));

const paths={
 chat:'<path d="M5 4h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H9l-6 4V6a2 2 0 0 1 2-2Zm3 5h8m-8 4h5"/>',
 finance:'<path d="M4 20h16M6 16v-4m6 4V8m6 8V4m-13 4 6-5 4 2 4-3"/>',
 sales:'<path d="M3 4h2l2 12h12l2-9H6"/><circle cx="9" cy="20" r="1"/><circle cx="18" cy="20" r="1"/>',
 inventory:'<path d="M3 21V9l9-6 9 6v12M7 21V11h10v10M3 21h18M7 15h10m-10 3h10m-7-7v10m4-10v10"/>',
 transport:'<path d="M3 5h11v12H3V5Zm11 5h4l3 4v3h-7"/><circle cx="7" cy="18" r="2"/><circle cx="18" cy="18" r="2"/>',
 people:'<circle cx="9" cy="7" r="3"/><path d="M3 21v-3a6 6 0 0 1 12 0v3m1-17a3 3 0 0 1 0 6m2 4a5 5 0 0 1 3 4v3"/>',
 marketing:'<path d="m4 10 13-5v14L4 14v-4Zm13 0h4v4h-4M7 15l2 6h4l-2-5"/>',
 services:'<path d="m14 5 5 5M9 10l-6 6a3 3 0 0 0 5 5l6-6M14 3a6 6 0 0 0-6 8l5 5a6 6 0 0 0 8-6l-4 3-4-4 3-4-2-2Z"/>',
 argos:'<path d="M8.5 6.5c.9-1.3 2.2-2 3.5-2s2.6.7 3.5 2c-.9 1.3-2.2 2-3.5 2s-2.6-.7-3.5-2Zm-6 9.5c1-1.4 2.5-2.2 4-2.2s3 .8 4 2.2c-1 1.4-2.5 2.2-4 2.2s-3-.8-4-2.2Zm11 0c1-1.4 2.5-2.2 4-2.2s3 .8 4 2.2c-1 1.4-2.5 2.2-4 2.2s-3-.8-4-2.2Z"/><circle cx="12" cy="6.5" r="1"/><circle cx="6.5" cy="16" r="1"/><circle cx="17.5" cy="16" r="1"/>',
 agents:'<rect x="4" y="7" width="16" height="14" rx="4"/><path d="M12 7V3M2 12v5m20-5v5M9 16h6"/><circle cx="9" cy="12" r=".5"/><circle cx="15" cy="12" r=".5"/>',
 nexus:'<circle cx="6" cy="12" r="2"/><circle cx="18" cy="6" r="2"/><circle cx="18" cy="18" r="2"/><path d="M8 11.2 16 7.2m0 9.6L8 12.8"/>',
 studio:'<rect x="3" y="4" width="18" height="16" rx="3"/><path d="m10 9 5 3-5 3V9ZM3 8h18"/>',
 productivity:'<rect x="4" y="4" width="16" height="17" rx="3"/><path d="M8 3v3m8-3v3M4 10h16m-12 5 3 3 5-5"/>',
 pos:'<rect x="3" y="3" width="18" height="12" rx="2"/><path d="M9 15v5m6-5v5M6 21h12M7 7h5m-5 4h9"/>',
};
const styles=`
 :host{display:inline-flex;position:relative;flex:none;font-family:var(--mastererp-font-family,Arimo,Arial,sans-serif);font-size:14px;line-height:1.5;color:var(--inventory-launcher-text,#374151);--border:var(--inventory-launcher-border,#e8edf3);--muted:var(--inventory-launcher-muted,#667085)}
 *{box-sizing:border-box}[hidden]{display:none!important}button{font:inherit;cursor:pointer;border:0;background:transparent;color:var(--muted)}
 .trigger,.close{display:grid;place-items:center;padding:0;border-radius:50%}.trigger{width:42px;height:42px}.trigger svg{width:23px;height:23px;fill:currentColor}
 .trigger:hover,.trigger[aria-expanded=true],.close:hover{background:var(--inventory-launcher-hover,#edf3fc);color:var(--inventory-launcher-accent,#2563b8)}button:focus-visible,a:focus-visible{outline:2px solid var(--inventory-launcher-accent,#2563b8);outline-offset:3px}
 .panel{position:absolute;right:0;top:calc(100% + 14px);z-index:1000;width:350px;max-width:calc(100vw - 32px);max-height:calc(100dvh - 110px);overflow:auto;overscroll-behavior:contain;padding:20px;background:var(--inventory-launcher-bg,#fff);border:1px solid var(--border);border-radius:22px;box-shadow:0 12px 40px #253c6521;text-align:left}
 .heading{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:18px}.heading strong{font-size:15px;font-weight:500}.heading p{margin:4px 0 0;font-size:12px;color:var(--muted)}.close{width:30px;height:30px;font-size:24px;flex:none}
 .grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px}.tile{display:flex;flex-direction:column;align-items:center;gap:9px;min-width:0;padding:14px 5px 12px;border-radius:14px;text-decoration:none;color:var(--inventory-launcher-text,#374151);font-size:12px;font-weight:400;text-align:center;line-height:1.4}
 a.tile:hover{background:var(--inventory-launcher-hover,#f4f7fc)}.current{background:var(--inventory-launcher-current,#f0f6ff)}.tile small{font-size:10px;color:var(--muted);margin-top:-5px}.icon{display:grid;place-items:center;width:48px;height:48px;border-radius:15px;background:var(--inventory-launcher-icon-bg,#edf4ff);color:var(--inventory-launcher-accent,#3473cf)}.icon svg{width:28px;height:28px}
 .violet{background:var(--uon-launcher-icon-surface,#f0edfc);color:var(--uon-launcher-icon-color,#7860c5)}.teal{background:var(--uon-launcher-icon-surface,#e8f6f3);color:var(--uon-launcher-icon-color,#278575)}.orange{background:var(--uon-launcher-icon-surface,#fff1e6);color:var(--uon-launcher-icon-color,#b66a2d)}.rose{background:var(--uon-launcher-icon-surface,#fbeef3);color:var(--uon-launcher-icon-color,#b65f83)}.slate{background:var(--uon-launcher-icon-surface,#edf1f6);color:var(--uon-launcher-icon-color,#60718b)}.indigo{background:var(--uon-launcher-icon-surface,#edf0ff);color:var(--uon-launcher-icon-color,#5e6cba)}
 .note{margin:18px 0 0;padding-top:14px;border-top:1px solid var(--border);font-size:12px;line-height:1.6;color:var(--muted)}
 @media(max-width:600px){.panel{position:fixed;right:16px;top:84px;width:350px;max-height:calc(100dvh - 100px)}.grid{gap:4px}}
`;
const svg=name=>`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths[name]}</svg>`;
const uonifyMark=()=>`<svg class="uonify-logo" viewBox="0 0 40 24" aria-hidden="true"><defs><linearGradient id="uonify-rail-gradient" x1="40" y1="0" x2="4" y2="24" gradientUnits="userSpaceOnUse"><stop stop-color="#0473e6"/><stop offset="1" stop-color="#32bcc3"/></linearGradient></defs><g transform="translate(1.72741 1) scale(.13253012)"><path fill="url(#uonify-rail-gradient)" d="M133.709 17.292 246 103.95V0h29.75v165.75L115.535 41.161A53 53 0 1 0 134.949 72.5l30.066 23.25a83 83 0 1 1-31.306-78.458Z"/></g></svg>`;
const moduleIcon=module=>module.id==='uonify'?uonifyMark():svg(module.icon);
export function launcherIconSvg(name){return paths[name]?svg(name):'';}

if(typeof window!=='undefined'&&!window.customElements.get('mastererp-module-launcher')){
 class ModuleLauncher extends HTMLElement{
  static observedAttributes=['current-app'];
  constructor(){
   super();this.attachShadow({mode:'open'});this.opened=false;
   this.outside=event=>{if(!event.composedPath().includes(this))this.close();};
   this.escape=event=>{if(event.key==='Escape'){event.preventDefault();this.close(true);}};
  }
  connectedCallback(){this.render();}
  disconnectedCallback(){this.stopListening();}
  attributeChangedCallback(){if(this.isConnected)this.render();}
  stopListening(){document.removeEventListener('pointerdown',this.outside);document.removeEventListener('focusin',this.outside);document.removeEventListener('keydown',this.escape);}
  close(focus=false){
   this.opened=false;this.stopListening();const trigger=this.shadowRoot.querySelector('.trigger'),panel=this.shadowRoot.querySelector('.panel');
   trigger?.setAttribute('aria-expanded','false');if(panel)panel.hidden=true;if(focus)trigger?.focus();
  }
  toggle(){
   if(this.opened){this.close();return;}this.opened=true;this.shadowRoot.querySelector('.panel').hidden=false;this.shadowRoot.querySelector('.trigger').setAttribute('aria-expanded','true');
   document.addEventListener('pointerdown',this.outside);document.addEventListener('focusin',this.outside);document.addEventListener('keydown',this.escape);
  }
  render(){
   this.close();const current=this.getAttribute('current-app');
   // Only fixed catalogue constants are rendered; no remote code or user-provided HTML.
   this.shadowRoot.innerHTML=`<style>${styles}</style>
    <button class="trigger" type="button" aria-label="Abrir aplicaciones" title="Aplicaciones Uonify" aria-expanded="false" aria-controls="module-panel"><svg viewBox="0 0 24 24" aria-hidden="true">${[5,12,19].flatMap(y=>[5,12,19].map(x=>`<circle cx="${x}" cy="${y}" r="1.6"/>`)).join('')}</svg></button>
    <section id="module-panel" class="panel" aria-label="Aplicaciones Uonify" hidden><div class="heading"><div><strong>Tu espacio de trabajo</strong><p>Uonify</p></div><button type="button" class="close" aria-label="Cerrar aplicaciones">×</button></div>
     <div class="grid">${MODULES.map(module=>{
      const active=module.id===current,content=`<span class="icon ${module.color} ${module.id==='uonify'?'uonify-icon':''}">${moduleIcon(module)}</span><span>${module.name}</span><small>${active?'Estás aquí':module.href?'Abrir aplicación':'Pendiente'}</small>`;
      return active?`<div class="tile current" aria-current="true">${content}</div>`:module.href?`<a class="tile" href="${module.href}" target="_self">${content}</a>`:`<div class="tile" aria-disabled="true">${content}</div>`;
     }).join('')}</div><p class="note">Cada aplicación valida tu acceso. Los módulos pendientes todavía no están disponibles.</p></section>`;
   const trigger=this.shadowRoot.querySelector('.trigger');trigger.addEventListener('click',()=>this.toggle());
   trigger.addEventListener('keydown',event=>{if(event.key==='ArrowDown'){event.preventDefault();if(!this.opened)this.toggle();this.shadowRoot.querySelector('.grid a')?.focus();}});
   this.shadowRoot.querySelector('.close').addEventListener('click',()=>this.close(true));
  }
 }
 window.customElements.define('mastererp-module-launcher',ModuleLauncher);
}


// Related navigation uses the same fixed catalogue/icons as the nine-dot launcher.
const railStyles=`
 :host{display:block;font-family:var(--mastererp-font-family,Arimo,Arial,sans-serif);color:#4b5563}*{box-sizing:border-box}
 nav{display:flex;flex-direction:column;align-items:center;gap:14px;padding:20px 4px;background:var(--inventory-rail-bg,#f6f8fc)}
 .service{display:flex;flex-direction:column;align-items:center;gap:6px;width:64px;padding:8px 2px;color:var(--inventory-launcher-muted,#667085);text-decoration:none;border-radius:12px;font-size:10px;line-height:1.4;text-align:center;font-weight:400}
 .icon{display:grid;place-items:center;width:44px;height:40px;border-radius:13px;color:var(--inventory-launcher-muted,#667085)}.icon svg{width:23px;height:23px}.uonify-icon{width:48px;height:48px;border:1px solid var(--inventory-launcher-border,#d9e1eb);border-radius:50%;background:var(--inventory-launcher-bg,#fff)}.uonify-icon .uonify-logo{width:38px;height:28px}
 a:hover .icon{background:var(--inventory-launcher-hover,#eaf1fa);color:var(--inventory-launcher-accent,#2563b8)}.current .icon{background:var(--inventory-launcher-current,#dceeff);color:var(--inventory-launcher-accent,#096bdc)}.current{color:var(--inventory-launcher-accent,#096bdc)}
 a:focus-visible{outline:2px solid var(--inventory-launcher-accent,#2563eb);outline-offset:1px}.service span:last-child{max-width:60px;overflow-wrap:anywhere}
 @media(max-width:800px){nav{flex-direction:row;justify-content:center;gap:8px;padding:5px 8px;min-height:72px}.service{padding:3px 2px;gap:2px}.icon{height:36px}}
`;
if(typeof window!=='undefined'&&!window.customElements.get('mastererp-related-services')){
 class RelatedServices extends HTMLElement{
  static observedAttributes=['current-app','related-apps'];
  constructor(){super();this.attachShadow({mode:'open'});}
  connectedCallback(){this.render();}
  attributeChangedCallback(){if(this.isConnected)this.render();}
  render(){
   const current=this.getAttribute('current-app');
   const ids=(this.getAttribute('related-apps')||'uonify,ecommerce,finance,inventory').split(',');
   const modules=[...new Set(ids)].map(id=>MODULES.find(module=>module.id===id)).filter(module=>module?.href);
   // Attribute values only select catalogue entries; never interpolate user HTML.
   this.shadowRoot.innerHTML=`<style>${railStyles}</style><nav aria-label="Servicios relacionados">${modules.map(module=>{
    const active=module.id===current,label=module.id==='uonify'?'Chat':module.name;
    const content=`<span class="icon ${module.id==='uonify'?'uonify-icon':''}">${moduleIcon(module)}</span><span>${label}</span>`;
    return active?`<span class="service current" aria-current="page" aria-label="${module.name}, aplicación actual" title="${module.name}: aplicación actual">${content}</span>`:`<a class="service" href="${module.href}" target="_self" aria-label="Ir a ${module.name}" title="${module.name}">${content}</a>`;
   }).join('')}</nav>`;
  }
 }
 window.customElements.define('mastererp-related-services',RelatedServices);
}
