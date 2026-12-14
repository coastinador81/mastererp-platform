/** Freeze scroll synchronously once the product long press owns the gesture. */
export function lockProductDragScroll(): () => void {
  if (typeof document === 'undefined') return () => {};
  const elements = Array.from(document.querySelectorAll<HTMLElement>('*')).filter(element => {
    const style = getComputedStyle(element);
    return /auto|scroll/.test(style.overflowX + style.overflowY) &&
      (element.scrollHeight > element.clientHeight || element.scrollWidth > element.clientWidth);
  });
  const nodes = [...new Set([document.documentElement, document.body, ...elements])];
  const properties = ['overflow-x', 'overflow-y', 'touch-action', 'overscroll-behavior'];
  const saved = nodes.map(element => ({element, left: element.scrollLeft, top: element.scrollTop,
    styles: properties.map(property => [property, element.style.getPropertyValue(property), element.style.getPropertyPriority(property)])}));
  for (const {element} of saved) {
    element.style.setProperty('overflow-x', 'hidden', 'important');
    element.style.setProperty('overflow-y', 'hidden', 'important');
    element.style.setProperty('touch-action', 'none', 'important');
    element.style.setProperty('overscroll-behavior', 'none', 'important');
  }
  const prevent = (event: Event) => { if (event.cancelable) event.preventDefault(); };
  document.addEventListener('touchmove', prevent, {capture: true, passive: false});
  document.addEventListener('wheel', prevent, {capture: true, passive: false});
  let released = false;
  return () => {
    if (released) return;
    released = true;
    document.removeEventListener('touchmove', prevent, true);
    document.removeEventListener('wheel', prevent, true);
    for (const {element, styles, left, top} of saved) {
      for (const [property, value, priority] of styles) {
        if (value) element.style.setProperty(property, value, priority);
        else element.style.removeProperty(property);
      }
      element.scrollLeft = left;
      element.scrollTop = top;
    }
  };
}
