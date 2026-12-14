import type { ReactNode } from 'react';
import { createPortal } from 'react-dom';

/** Preserve React/router context while escaping the route's clipped web viewport. */
export function ProductOverlay({children, enabled}: {children: ReactNode; enabled: boolean}) {
  return enabled && typeof document !== 'undefined' ? createPortal(children, document.body) : children;
}
