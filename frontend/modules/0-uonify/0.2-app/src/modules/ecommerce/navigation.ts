import { workspaceRoot, workspaceSections, recordRoutes } from '../../../../../2.3-ecommerce/src/navigation.mjs';
export const ECOMMERCE_ROOT = workspaceRoot;
export const ecommerceSections = workspaceSections;

export function ecommerceSectionPath(section: keyof typeof ecommerceSections): string {
  return ECOMMERCE_ROOT + '/' + ecommerceSections[section];
}

export type CatalogSection = 'products' | 'categories' | 'attributes' | 'brands' | 'suppliers';

export function isCatalogSection(section: string | undefined): section is CatalogSection {
  return section === 'products' || section === 'categories' || section === 'attributes'
    || section === 'brands' || section === 'suppliers';
}

export function isEcommerceScreen(path: string): boolean {
  return Object.entries(ecommerceSections).some(([key, section]) => {
    const base = ECOMMERCE_ROOT + '/' + section;
    if (path === base) return true;
    if (!path.startsWith(base + '/') || !recordRoutes.includes(key)) return false;
    const detail = path.slice(base.length + 1);
    if (isCatalogSection(key) && detail === 'nuevo/alta') return true;
    return Boolean(detail) && !detail.includes('/');
  });
}
