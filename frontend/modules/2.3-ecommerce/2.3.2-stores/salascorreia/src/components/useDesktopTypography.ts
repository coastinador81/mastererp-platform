import { useEffect } from 'react';

const SIZES = new Set([10, 12, 13, 14]);
const ATTRIBUTE = 'data-salas-desktop-font';

/** Apply the approved desktop scale to rendered text, including lazy route styles.
 * Snapshot before applying overrides so nested text is never enlarged twice.
 * Font icons/SVG are deliberately excluded. Mobile unmount removes all overrides.
 */
export function useDesktopTypography(enabled: boolean) {
  useEffect(() => {
    if (!enabled || typeof document === 'undefined') return;
    let frame = 0;
    const pending = new Set<Element>();
    const marked = new Set<HTMLElement>();
    const classify = () => {
      frame = 0;
      const candidates = new Set<HTMLElement>();
      for (const node of pending) {
        if (node instanceof HTMLElement) candidates.add(node);
        node.querySelectorAll<HTMLElement>('*').forEach(item => candidates.add(item));
      }
      pending.clear();
      const changes: [HTMLElement, number][] = [];
      for (const node of candidates) {
        if (node.hasAttribute(ATTRIBUTE) || !node.closest('#salas-desktop-root, #salas-desktop-toast')) continue;
        const input = node.matches('input, textarea, select');
        const text = [...node.childNodes].some(child => child.nodeType === Node.TEXT_NODE && child.textContent?.trim());
        if (!input && !text) continue;
        if (node.closest('svg, script, style') || node.getAttribute('aria-hidden') === 'true') continue;
        const computed = getComputedStyle(node);
        if (/ionicons|feather|materialicons|fontawesome|entypo|simplelineicons/i.test(computed.fontFamily)) continue;
        const size = Number.parseFloat(computed.fontSize);
        if (SIZES.has(size)) changes.push([node, size]);
      }
      for (const [node, size] of changes) { node.setAttribute(ATTRIBUTE, String(size)); marked.add(node); }
    };
    const schedule = (node: Element) => {
      pending.add(node);
      if (!frame) frame = requestAnimationFrame(classify);
    };
    const observer = new MutationObserver(records => {
      for (const record of records) {
        if (record.type === 'childList') {
          record.addedNodes.forEach(node => { if (node instanceof Element) schedule(node); });
          if (record.target instanceof Element && [...record.addedNodes].some(node => node.nodeType === Node.TEXT_NODE)) schedule(record.target);
        } else if (record.target.parentElement) schedule(record.target.parentElement);
      }
    });
    observer.observe(document.body, { childList: true, subtree: true, characterData: true });
    schedule(document.body);
    return () => {
      observer.disconnect();
      cancelAnimationFrame(frame);
      marked.forEach(node => node.removeAttribute(ATTRIBUTE));
      pending.clear();
    };
  }, [enabled]);
}
