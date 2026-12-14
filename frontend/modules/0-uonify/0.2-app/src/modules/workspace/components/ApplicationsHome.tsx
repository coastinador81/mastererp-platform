import '../styles/applications-home.css';
import { useEffect } from 'react';
import { Link } from 'react-router';
import { ErpConnectionCard, useMastererp } from '@/modules/erp';
import { serviceCatalogForModules, servicePath } from '../model/services';
import { Alert, Button, Spinner } from '@/shared/ui';

/** Uses the existing effective module catalog; links never grant authorization. */
export function ApplicationsHome() {
  const status = useMastererp(state => state.status);
  const moduleCatalog = useMastererp(state => state.moduleCatalog);
  const check = useMastererp(state => state.check);
  useEffect(() => { if (status === 'idle') void check(); }, [status, check]);
  const entries = serviceCatalogForModules(moduleCatalog).filter(entry => entry.status === 'active' && status === 'connected');
  return <section className="applications-home" aria-label="Mis aplicaciones">
    <header><h1>Mis aplicaciones</h1><p>Trabaja con los módulos de tu espacio. No necesitas configurar la IA para utilizarlos.</p></header>
    {status === 'checking' || status === 'idle' ? <Spinner label="Consultando aplicaciones…" /> : null}
    {status !== 'checking' && status !== 'idle' && status !== 'connected' ? <Alert title="Revisa el acceso a tus aplicaciones"><p>Comprueba tu sesión y el espacio seleccionado.</p><Button onClick={() => void check()}>Actualizar acceso</Button></Alert> : null}
    <ErpConnectionCard />
    <div className="applications-home-grid">{entries.map(entry => <Link key={entry.id} to={servicePath(entry.id)}><img src={entry.iconSrc} alt="" width={32} height={32}/><span>{entry.name}</span></Link>)}</div>
    <p>La conversación con Uony se prepara por separado.</p><Link to="/espacio">Preparar o abrir Uony</Link>
  </section>;
}
