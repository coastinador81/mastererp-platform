import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from '@/shared/i18n';
import DeliveryConfiguration from '../../../../../2.3-ecommerce/2.3.2-stores/src/DeliveryConfiguration.jsx';
import TranslationConfiguration from '../../../../../2.3-ecommerce/2.3.2-stores/src/TranslationConfiguration.jsx';
import PaymentConfiguration from '../../../../../2.3-ecommerce/2.3.2-stores/src/PaymentConfiguration.jsx';
import type { StoreSummary, StoreWorkspaceRuntime } from '../../../../../2.3-ecommerce/2.3.2-stores/src/storeWorkspace';

type BaseRuntime = Pick<StoreWorkspaceRuntime, 'api' | 'tenant' | 'company' | 'request' | 'permissions'> & { invalidateReads?: () => void };

export function StoresWorkspace({ runtime, section }: { runtime: BaseRuntime; section: 'payments' | 'delivery' | 'translations' }) {
  const { t } = useTranslation();
  const { api, tenant, company, request, permissions } = runtime;
  const [stores, setStores] = useState<StoreSummary[]>([]);
  const [store, setStore] = useState('');
  const [state, setState] = useState<'loading' | 'ready' | 'error'>('loading');
  const base = api + '/v1/companies/' + encodeURIComponent(company) + '/stores';

  const refresh = useCallback(async (signal?: AbortSignal) => {
    const headers = { 'X-Tenant-Id': tenant };
    try {
      const [directory, selection] = await Promise.all([
        request(base, { headers, signal }) as Promise<{ items: StoreSummary[] }>,
        request(base + '/selection', { headers, signal }) as Promise<{ store_id: string | null }>,
      ]);
      if (signal?.aborted) return;
      setStores(directory.items);
      setStore(current => {
        const selected = permissions.includes('digital_sales.ecommerce.write') ? selection.store_id : current || selection.store_id;
        return directory.items.find(item => item.id === selected)?.id ?? directory.items[0]?.id ?? '';
      });
      setState('ready');
    } catch {
      if (!signal?.aborted) setState('error');
    }
  }, [base, tenant, permissions, request]);

  useEffect(() => {
    const controller = new AbortController();
    void Promise.resolve().then(() => refresh(controller.signal));
    return () => controller.abort();
  }, [refresh]);

  async function selectStore(id: string) {
    if (permissions.includes('digital_sales.ecommerce.write')) {
      const selection = await request(base + '/selection', {
        method: 'PUT',
        headers: { 'X-Tenant-Id': tenant, 'Content-Type': 'application/json' },
        body: JSON.stringify({ store_id: id }),
      }) as { store_id: string };
      setStore(selection.store_id);
    } else {
      setStore(id);
    }
  }

  if (state === 'loading') return <p className="product-pim-loading" role="status">{t('ecommerce.loadingStores')}</p>;
  if (state === 'error') return <div role="alert">
    <p>{t('ecommerce.storesError')}</p>
    <button className="ops-button secondary" onClick={() => { setState('loading'); void refresh(); }}>{t('common.retry')}</button>
  </div>;

  const storeRuntime = { ...runtime, stores, store, setStores, selectStore, refresh: (force = false) => {
    if (force) runtime.invalidateReads?.();
    return refresh();
  } };
  if (section === 'translations') return <TranslationConfiguration key={`${tenant}:${company}:${store}`} runtime={storeRuntime} />;
  return section === 'payments'
    ? <PaymentConfiguration runtime={storeRuntime} />
    : <DeliveryConfiguration runtime={storeRuntime} />;
}
