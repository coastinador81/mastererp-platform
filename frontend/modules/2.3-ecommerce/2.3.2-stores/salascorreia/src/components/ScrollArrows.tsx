import { useEffect, useId, useRef, useState, type ComponentRef, type RefObject } from 'react';
import { View } from 'react-native';
import { useReducedMotion } from './useReducedMotion';
import './scroll-arrows.css';
import { draggedScrollTop, scrollThumbGeometry } from '../scroll-thumb.mjs';

type Props = { root: RefObject<ComponentRef<typeof View> | null> };
/** Controles web del scroll activo: no interceptan rueda, gestos ni navegación horizontal. */
export function ScrollArrows({ root }: Props) {
  const target = useRef<HTMLElement | null>(null);
  const thumbId = useId().replace(/[^a-zA-Z0-9_-]/g, '');
  const geometry = useRef({maximum: 0, travel: 0});
  const drag = useRef<{pointer: number; y: number; start: number; moved: boolean; direction: number} | null>(null);
  const [state, setState] = useState({ visible: false, up: false, down: false, top: 4, progress: 0, controls: '' });
  const reduced = useReducedMotion();
  useEffect(() => {
    const rootElement = root.current as unknown as HTMLElement | null;
    if (!rootElement) return;
    const scope = rootElement;
    let frame = 0;
    let active: HTMLElement | null = null;
    const observed = new Set<Element>();
    const assignedIds = new Set<HTMLElement>();
    const bounds = () => scope.getBoundingClientRect();
    function eligible(element: HTMLElement) {
      const box = element.getBoundingClientRect(), view = bounds();
      return !element.closest('[inert], [aria-hidden="true"]') && element.clientHeight > 60 &&
        element.scrollHeight > element.clientHeight + 2 && /auto|scroll/.test(getComputedStyle(element).overflowY) &&
        box.bottom > view.top && box.top < view.bottom && box.right > view.left + 1 && box.left < view.right - 1;
    }
    function update() {
      if (!active || !active.isConnected || !eligible(active)) {
        active?.classList.remove('storefront-arrow-scroll');
        if (active && assignedIds.has(active)) { active.removeAttribute('id'); assignedIds.delete(active); }
        const candidates = Array.from(scope.querySelectorAll<HTMLElement>('*')).filter(element => /auto|scroll/.test(getComputedStyle(element).overflowY));
        for (const element of observed) { if (!scope.contains(element)) { resize.unobserve(element); observed.delete(element); } }
        for (const element of candidates) {
          for (const node of [element, element.firstElementChild]) {
            if (node && !observed.has(node)) { observed.add(node); resize.observe(node); }
          }
        }
        active = candidates.filter(eligible)
          .sort((a, b) => b.clientHeight * b.clientWidth - a.clientHeight * a.clientWidth)[0] || null;
        active?.classList.add('storefront-arrow-scroll');
      }
      target.current = active;
      if (active && !active.id) { active.id = `storefront-scroll-${thumbId}`; assignedIds.add(active); }
      const metrics = active ? scrollThumbGeometry(active.scrollTop, active.scrollHeight, active.clientHeight,
        active.getBoundingClientRect().top, bounds().top, scope.clientHeight) : {maximum: 0, travel: 0, top: 4, ratio: 0};
      geometry.current = {maximum: metrics.maximum, travel: metrics.travel};
      const next = { visible: Boolean(active), up: Boolean(active && active.scrollTop > 1),
        down: Boolean(active && active.scrollTop + active.clientHeight < active.scrollHeight - 2),
        top: Math.round(metrics.top * 100) / 100, progress: Math.round(metrics.ratio * 100), controls: active?.id || '' };
      setState(previous => Object.keys(next).every(key => previous[key as keyof typeof next] === next[key as keyof typeof next]) ? previous : next);
    }
    const schedule = () => { cancelAnimationFrame(frame); frame = requestAnimationFrame(update); };
    function detect(event: Event) {
      let element = event.target instanceof HTMLElement ? event.target : null;
      while (element && scope?.contains(element)) {
        if (eligible(element)) {
          if (active !== element) { active?.classList.remove('storefront-arrow-scroll'); if (active && assignedIds.has(active)) { active.removeAttribute('id'); assignedIds.delete(active); } active = element; active.classList.add('storefront-arrow-scroll'); }
          break;
        }
        element = element.parentElement;
      }
      schedule();
    }
    const resize = new ResizeObserver(schedule);
    resize.observe(scope);
    const changes = new MutationObserver(schedule);
    changes.observe(scope, {childList: true, characterData: true, subtree: true, attributes: true, attributeFilter: ['inert']});
    scope.addEventListener('load', schedule, true);
    scope.addEventListener('scroll', detect, true);
    scope.addEventListener('pointerdown', detect);
    scope.addEventListener('focusin', detect);
    window.addEventListener('resize', schedule);
    schedule();
    return () => {
      cancelAnimationFrame(frame); resize.disconnect(); changes.disconnect();
      active?.classList.remove('storefront-arrow-scroll');
      for (const element of assignedIds) { if (element.id === `storefront-scroll-${thumbId}`) element.removeAttribute('id'); }
      scope.removeEventListener('load', schedule, true);
      scope.removeEventListener('scroll', detect, true);
      scope.removeEventListener('pointerdown', detect);
      scope.removeEventListener('focusin', detect);
      window.removeEventListener('resize', schedule);
    };
  }, [root, thumbId]);
  if (!state.visible) return null;
  function move(direction: number) {
    const element = target.current;
    element?.scrollBy({top: direction * Math.max(100, element.clientHeight * .65), behavior: reduced ? 'instant' : 'smooth'});
  }
  function finish(pointer: number, cancelled = false) {
    const current = drag.current;
    drag.current = null;
    if (!cancelled && current?.pointer === pointer && !current.moved && current.direction) move(current.direction);
  }
  return <div className="storefront-scroll-arrows" style={{top: state.top}}
    role="scrollbar" aria-label="Desplazamiento de la página" aria-orientation="vertical"
    aria-valuemin={0} aria-valuemax={100} aria-valuenow={state.progress} aria-valuetext={`${state.progress}% recorrido`}
    aria-controls={state.controls} tabIndex={0}
    onKeyDown={event => {
      const element = target.current;
      if (!element) return;
      if (event.key === 'ArrowUp' || event.key === 'PageUp') { event.preventDefault(); move(-1); }
      else if (event.key === 'ArrowDown' || event.key === 'PageDown') { event.preventDefault(); move(1); }
      else if (event.key === 'Home' || event.key === 'End') {
        event.preventDefault(); element.scrollTo({top: event.key === 'Home' ? 0 : Math.max(0, element.scrollHeight - element.clientHeight), behavior: reduced ? 'instant' : 'smooth'});
      }
    }}
    onPointerDown={event => {
      if (event.button !== 0 || !target.current) return;
      event.stopPropagation();
      const button = event.target instanceof Element ? event.target.closest<HTMLButtonElement>('button') : null;
      drag.current = {pointer: event.pointerId, y: event.clientY, start: target.current.scrollTop, moved: false,
        direction: button?.disabled ? 0 : Number(button?.dataset.direction || 0)};
      event.currentTarget.setPointerCapture(event.pointerId);
    }}
    onPointerMove={event => {
      const current = drag.current;
      if (!current || current.pointer !== event.pointerId || !target.current) return;
      const distance = event.clientY - current.y;
      if (Math.abs(distance) > 3) current.moved = true;
      if (!current.moved) return;
      event.preventDefault(); event.stopPropagation();
      target.current.scrollTo({top: draggedScrollTop(current.start, distance, geometry.current.maximum, geometry.current.travel), behavior: 'instant'});
    }}
    onPointerUp={event => {
      event.stopPropagation(); finish(event.pointerId);
      if (event.currentTarget.hasPointerCapture(event.pointerId)) event.currentTarget.releasePointerCapture(event.pointerId);
    }}
    onPointerCancel={event => finish(event.pointerId, true)} onLostPointerCapture={() => { drag.current = null; }}
    onClickCapture={event => { if (event.detail > 0) {event.preventDefault(); event.stopPropagation();} }}>
    <button type="button" data-direction="-1" tabIndex={-1} aria-label="Desplazar hacia arriba" disabled={!state.up}
      onClick={event => { if (event.detail === 0) move(-1); }}>
      <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M5 12 10 7 15 12Z" /></svg>
    </button>
    <button type="button" data-direction="1" tabIndex={-1} aria-label="Desplazar hacia abajo" disabled={!state.down}
      onClick={event => { if (event.detail === 0) move(1); }}>
      <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M5 8 10 13 15 8Z" /></svg>
    </button>
  </div>;
}
