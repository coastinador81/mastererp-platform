import { useId } from 'react';
import { Button, Select } from '@/shared/ui';
import { openSignIn } from '@/modules/auth';
import { useMastererp } from '../hooks/useMastererp';
import '../styles/connection.css';

/** Context picker. Authentication belongs to the central login, not module connections. */
export function ErpConnectionCard({ contextOnly = false }: { contextOnly?: boolean }) {
  const { status, message, recoveryRequired, spaces, tenant, context, company, check, selectTenant, selectCompany } = useMastererp();
  const uid = useId();
  const on = status === 'connected';
  const reauthenticate = () => void openSignIn({ reauthenticate: true, service: contextOnly ? 'ecommerce' : 'erp' });
  return <section className="erp-connection" aria-labelledby={`${uid}-title`}>
    <div className="erp-connection-head"><h3 id={`${uid}-title`}>Espacio y empresa</h3></div>
    {!message && status === 'error' && <p role="status">No se ha podido verificar el acceso. Vuelve a intentarlo.</p>}
    {message && <p className="erp-connection-message" role="status">{message}</p>}
    {(on || status === 'no-access') && <div className="erp-connection-fields">
      {(spaces.length > 1 || spaces.length === 1 && !tenant) && <label className="product-filter-field" htmlFor={`${uid}-tenant`}>
        <span>Espacio</span>
        <Select id={`${uid}-tenant`} value={tenant} onChange={event => void selectTenant(event.target.value)}>
          <option value="">Selecciona un espacio</option>
          {spaces.map(space => <option key={space.id} value={space.id}>{space.name}</option>)}
        </Select>
      </label>}
      {context && context.companies.length > 1 ? <label className="product-filter-field" htmlFor={`${uid}-company`}>
        <span>Empresa</span>
        <Select id={`${uid}-company`} value={company} onChange={event => selectCompany(event.target.value)}>
          <option value="">Selecciona una empresa</option>
          {context.companies.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
        </Select>
      </label> : context?.companies.length === 1 ? <p className="erp-connection-message">
        {spaces.find(space => space.id === tenant)?.name} · {context.companies[0].name}
      </p> : null}
    </div>}
    {recoveryRequired && <Button type="button" variant="primary" size="sm" onClick={reauthenticate}>Volver a iniciar sesión</Button>}
    {status === 'error' && <Button type="button" variant="outline" size="sm" onClick={() => void check()}>Revalidar acceso</Button>}
  </section>;
}
