import '../styles/applications-home.css';
import { useEffect } from 'react';
import { Link } from 'react-router';
import { ErpConnectionCard, useMastererp } from '@/modules/erp';
import { serviceCatalogForModules, servicePath } from '../model/services';
import { Alert, Button, Spinner } from '@/shared/ui';
import { useTranslation } from '@/shared/i18n';

/** Uses the existing effective module catalog; links never grant authorization. */
export function ApplicationsHome() {
  const { t } = useTranslation();
  const status = useMastererp(state => state.status);
  const moduleCatalog = useMastererp(state => state.moduleCatalog);
  const check = useMastererp(state => state.check);
  useEffect(() => { if (status === 'idle') void check(); }, [status, check]);
  const entries = serviceCatalogForModules(moduleCatalog).filter(entry => entry.status === 'active' && status === 'connected');
  return <section className="applications-home" aria-label={t('workspace.applications')}>
    <header><h1>{t('workspace.applications')}</h1><p>{t('workspace.intro')}</p></header>
    {status === 'checking' || status === 'idle' ? <Spinner label={t('workspace.loading')} /> : null}
    {status !== 'checking' && status !== 'idle' && status !== 'connected' ? <Alert title={t('workspace.review')}><p>{t('workspace.session')}</p><Button onClick={() => void check()}>{t('workspace.refresh')}</Button></Alert> : null}
    <ErpConnectionCard />
    <div className="applications-home-grid">{entries.map(entry => <Link key={entry.id} to={servicePath(entry.id)}><img src={entry.iconSrc} alt="" width={32} height={32}/><span>{t('services.' + entry.id) === 'services.' + entry.id ? entry.name : t('services.' + entry.id)}</span></Link>)}</div>
    <p>{t('workspace.separate')}</p><Link to="/espacio">{t('workspace.prepare')}</Link>
  </section>;
}
