export function blurFocusedElement() {
  if (typeof document === 'undefined') return;
  const activeElement = document.activeElement as { blur?: () => void } | null;
  activeElement?.blur?.();
}
