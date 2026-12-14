import { useMemo, type ComponentProps } from 'react';
import { useMatch, useNavigate } from 'react-router';
import CatalogPage from '../../../../../2.3-ecommerce/2.3.4-catalog/src/CatalogPage.jsx';
import type { CatalogLocation } from '../../../../../2.3-ecommerce/2.3.4-catalog/src/CatalogPage';
import { ECOMMERCE_ROOT, ecommerceSectionPath, type CatalogSection } from './navigation';

function href(section: CatalogSection, id?: string | null, mode?: 'new' | 'view'): string {
  const base = ecommerceSectionPath(section);
  if (mode === 'new') return base + '/nuevo/alta';
  return id ? base + '/' + encodeURIComponent(id) : base;
}

export function CatalogWorkspace({ runtime, section }: {
  runtime: ComponentProps<typeof CatalogPage>['runtime'];
  section: CatalogSection;
}) {
  const navigate = useNavigate();
  const isNew = Boolean(useMatch(href(section, null, 'new')));
  const id = useMatch(href(section) + '/:id?')?.params.id;
  const navigation = useMemo(() => {
    const location: CatalogLocation = isNew ? { mode: 'new' } : id ? { mode: 'view', id } : { mode: 'list' };
    return { location, href, open: (path: string) => { void navigate(path); } };
  }, [id, isNew, navigate]);

  return <div onClick={event => {
    if (event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return;
    const target = event.target instanceof Element ? event.target.closest('a') : null;
    const path = target?.getAttribute('href');
    if (!path?.startsWith(ECOMMERCE_ROOT + '/catalogo/')) return;
    event.preventDefault();
    navigation.open(path);
  }}>
    <CatalogPage route={section} runtime={runtime} navigation={navigation} />
  </div>;
}
