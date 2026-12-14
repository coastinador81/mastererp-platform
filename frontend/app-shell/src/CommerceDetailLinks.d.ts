import type { ReactElement, ReactNode } from 'react';
type Href = (route: string, id?: string) => string;
export function CommerceNavigation(props: {href: Href; children: ReactNode}): ReactElement;
export function useCommerceHref(): Href;
export function DetailLink(props: {route: string; id: string; label?: string; className?: string}): ReactElement;
export function DetailBackLink(props: {route: string; label: string}): ReactElement;
