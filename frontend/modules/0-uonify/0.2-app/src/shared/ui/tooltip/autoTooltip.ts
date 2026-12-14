/**
 * Nombre al pasar el ratón en TODOS los botones de icono de la app, aunque no
 * usen IconButton ni [data-tooltip]. Un único escuchador en el documento:
 * - botón sin texto visible → muestra su aria-label (o su title);
 * - cualquier control con title → muestra el title con el estilo del kit y
 *   quita el title nativo (evita el globo del navegador, lento y doble).
 * Los elementos con [data-tooltip] siguen con el tooltip CSS del kit, y
 * [data-no-tooltip] lo desactiva. Se pinta en una capa fija sobre <body>, así
 * no la recorta ningún overflow ni cambia la maquetación del botón.
 */

const CONTROL = 'button, a[href], summary, [role="button"], [role="tab"], [role="menuitem"], [role="option"], [role="switch"], [role="link"]';
const HIDDEN_TEXT = '[aria-hidden="true"], .sr-only, .pim-sr-only, .adm-sr-only, svg, img';
const DELAY_MS = 300;
const GAP = 8;
const MARGIN = 6;

/** Texto que se ve en el control (sin iconos ni textos solo para lectores). */
export function visibleText(element: Element): string {
  const clone = element.cloneNode(true) as Element;
  clone.querySelectorAll(HIDDEN_TEXT).forEach(node => node.remove());
  return (clone.textContent ?? '').replace(/\s+/g, ' ').trim();
}

function labelledByText(element: Element): string {
  const ids = element.getAttribute('aria-labelledby');
  if (!ids) return '';
  return ids.split(/\s+/).map(id => document.getElementById(id)?.textContent?.trim() ?? '').filter(Boolean).join(' ');
}

/**
 * Texto de ayuda de un control, o '' si no lo necesita. Si tenía title, lo
 * pasa a data-title (y a aria-label cuando es solo icono) para que el
 * navegador no pinte además su globo nativo.
 */
export function tooltipTextFor(element: Element): string {
  if (element.hasAttribute('data-tooltip') || element.closest('[data-no-tooltip]')) return '';
  if (element.getAttribute('aria-expanded') === 'true') return '';
  const title = element.getAttribute('title');
  const shown = visibleText(element);
  if (title !== null) {
    element.setAttribute('data-title', title);
    element.removeAttribute('title');
    if (!shown && !element.hasAttribute('aria-label') && title.trim()) element.setAttribute('aria-label', title);
  }
  const text = (element.getAttribute('data-title') ?? '').trim()
    || (shown ? '' : (element.getAttribute('aria-label') ?? '').trim() || labelledByText(element));
  return text && text !== shown ? text : '';
}

function findControl(target: EventTarget | null): Element | null {
  if (!(target instanceof Element)) return null;
  const control = target.closest(CONTROL);
  if (!control) return null;
  // Un hijo con su propio [data-tooltip] ya tiene el del kit.
  if (target !== control && target.closest('[data-tooltip]') && control.contains(target.closest('[data-tooltip]'))) return null;
  return control;
}

/** Coloca la burbuja encima (o debajo si no cabe), centrada y dentro de la ventana. */
export function placeBubble(bubble: HTMLElement, anchor: DOMRect): void {
  const width = bubble.offsetWidth;
  const height = bubble.offsetHeight;
  const viewW = document.documentElement.clientWidth || window.innerWidth;
  const viewH = document.documentElement.clientHeight || window.innerHeight;
  let top = anchor.top - GAP - height;
  let below = false;
  if (top < MARGIN) { top = anchor.bottom + GAP; below = true; }
  if (below && top + height > viewH - MARGIN) top = Math.max(MARGIN, viewH - MARGIN - height);
  const left = Math.min(Math.max(MARGIN, anchor.left + anchor.width / 2 - width / 2), Math.max(MARGIN, viewW - MARGIN - width));
  bubble.style.top = `${Math.round(top)}px`;
  bubble.style.left = `${Math.round(left)}px`;
  bubble.dataset.side = below ? 'below' : 'above';
}

function isKeyboardFocus(element: Element): boolean {
  try { return element.matches(':focus-visible'); } catch { return false; }
}

/** Engancha los tooltips automáticos. Devuelve la función que los suelta. */
export function installAutoTooltip(doc: Document = document): () => void {
  const bubble = doc.createElement('div');
  bubble.className = 'pim-auto-tooltip';
  bubble.setAttribute('role', 'tooltip');
  bubble.setAttribute('aria-hidden', 'true');
  doc.body.appendChild(bubble);

  let current: Element | null = null;
  let timer: ReturnType<typeof setTimeout> | undefined;

  const hide = () => {
    clearTimeout(timer);
    current = null;
    bubble.classList.remove('is-visible');
  };

  const show = (control: Element, delay: number) => {
    const text = tooltipTextFor(control);
    if (!text) { hide(); return; }
    clearTimeout(timer);
    current = control;
    timer = setTimeout(() => {
      if (current !== control || !control.isConnected) return;
      if (doc.documentElement.hasAttribute('data-tooltips-hidden')) return;
      bubble.textContent = text;
      bubble.classList.add('is-visible');
      placeBubble(bubble, control.getBoundingClientRect());
    }, delay);
  };

  const onOver = (event: PointerEvent) => {
    if (event.pointerType && event.pointerType !== 'mouse' && event.pointerType !== 'pen') return;
    const control = findControl(event.target);
    if (control === current) return;
    if (control) show(control, DELAY_MS); else hide();
  };
  const onOut = (event: PointerEvent) => {
    if (!current) return;
    const next = event.relatedTarget;
    if (next instanceof Node && current.contains(next)) return;
    hide();
  };
  const onFocus = (event: FocusEvent) => {
    const control = findControl(event.target);
    if (control && isKeyboardFocus(control)) show(control, 0);
  };
  const onKey = (event: KeyboardEvent) => { if (event.key === 'Escape') hide(); };

  doc.addEventListener('pointerover', onOver, { passive: true });
  doc.addEventListener('pointerout', onOut, { passive: true });
  doc.addEventListener('pointerdown', hide, { passive: true });
  doc.addEventListener('focusin', onFocus);
  doc.addEventListener('focusout', hide);
  doc.addEventListener('keydown', onKey);
  doc.addEventListener('scroll', hide, { capture: true, passive: true });
  window.addEventListener('blur', hide);

  return () => {
    hide();
    doc.removeEventListener('pointerover', onOver);
    doc.removeEventListener('pointerout', onOut);
    doc.removeEventListener('pointerdown', hide);
    doc.removeEventListener('focusin', onFocus);
    doc.removeEventListener('focusout', hide);
    doc.removeEventListener('keydown', onKey);
    doc.removeEventListener('scroll', hide, { capture: true });
    window.removeEventListener('blur', hide);
    bubble.remove();
  };
}
