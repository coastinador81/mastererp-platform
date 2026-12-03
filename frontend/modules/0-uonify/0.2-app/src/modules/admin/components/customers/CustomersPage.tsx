import { useMemo, useState } from 'react';
import { Alert, Badge, Button, Dialog, Field, Input, Select } from '@/shared/ui';
import { useAdminMember } from '../../hooks/useAdminSession';
import { useAssistedCustomerOwnerAccess, useAssistedCustomerRetry, useAssistedCustomers, useAssistedStorefrontVerification } from '../../hooks/useCustomers';
import { formatDate } from '../../model/format';
import { can } from '../../model/permissions';
import type { AssistedCustomerIntake } from '../../model/types';
import { PageHeader, QueryState, TableWrap } from '../common/PageParts';
import { AssistedCustomerDialog } from './AssistedCustomerDialog';
import { EditCustomerModulesDialog } from './EditCustomerModulesDialog';

const STATUS_OPTIONS = [
  { value: 'READY', label: 'Alta lista' },
  { value: 'PROVISIONING', label: 'Aprovisionando' },
  { value: 'ACTION_REQUIRED', label: 'Requiere acción' },
  { value: 'ASSESSMENT_READY', label: 'Evaluación lista' },
];

const STATUS_LABELS = {
  READY: { label: 'Alta lista', tone: 'green' },
  PROVISIONING: { label: 'Aprovisionando', tone: 'blue' },
  ACTION_REQUIRED: { label: 'Requiere acción', tone: 'red' },
  ASSESSMENT_READY: { label: 'Evaluación lista', tone: 'amber' },
  CANCELLED: { label: 'Cancelada', tone: 'neutral' },
} as const;

const CUSTOMER_TOUR_KEY = 'uonify.admin.customers-tour.v3';

export function CustomersPage() {
  const member = useAdminMember();
  const [creating, setCreating] = useState(false);
  const [created, setCreated] = useState<AssistedCustomerIntake | null>(null);
  const [editing, setEditing] = useState<AssistedCustomerIntake | null>(null);
  const [query, setQuery] = useState('');
  const [status, setStatus] = useState('');
  // Se abre solo la primera vez: el estado inicial se lee una vez de localStorage, sin setState dentro de un efecto.
  const [tourOpen, setTourOpen] = useState(() => {
    try {
      return window.localStorage.getItem(CUSTOMER_TOUR_KEY) !== 'completed';
    } catch { return false; /* El tour sigue siendo reabrible aunque el navegador bloquee localStorage. */ }
  });
  const customers = useAssistedCustomers();
  const retry = useAssistedCustomerRetry();
  const ownerAccess = useAssistedCustomerOwnerAccess();
  const storefrontVerification = useAssistedStorefrontVerification();
  const closeTour = () => {
    try { window.localStorage.setItem(CUSTOMER_TOUR_KEY, 'completed'); } catch { /* sin persistencia */ }
    setTourOpen(false);
  };
  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return (customers.data ?? []).filter(customer =>
      (!status || customer.status === status) && (!needle || [customer.companyName, customer.ownerName,
        customer.ownerEmail, customer.customerRef, customer.tenantId ?? ''].some(value => value.toLowerCase().includes(needle)))
    );
  }, [customers.data, query, status]);

  return (
    <div className="adm-page">
      <PageHeader title="Clientes" description="Crea y consulta tenants, empresas e instalaciones. La infraestructura y los módulos se activan únicamente después de aprobar el plan."
        actions={<><Button variant="outline" onClick={() => setTourOpen(true)}>Ver recorrido guiado</Button>
          {can(member.role, 'customers.create') ? <Button variant="primary" icon="plus" onClick={() => setCreating(true)}>Nuevo cliente</Button> : null}</>} />
      <Alert tone="blue" title="Recorrido guiado del alta de clientes">
        <p>Consulta cómo registrar el cliente, revisar su instalación y comprobar el dominio público.</p>
        <Button variant="outline" onClick={() => setTourOpen(true)}>Ver recorrido guiado</Button>
      </Alert>
      {created ? <CreationResult intake={created} /> : null}
      <div className="adm-filters" role="search">
        <Field className="adm-search" label="Buscar">
          <Input type="search" placeholder="Empresa, correo, referencia o tenant" value={query} onChange={event => setQuery(event.target.value)} />
        </Field>
        <Field label="Estado">
          <Select value={status} onChange={event => setStatus(event.target.value)} placeholder="Todos" options={STATUS_OPTIONS} />
        </Field>
      </div>
      <QueryState isPending={customers.isPending} error={customers.error} onRetry={() => void customers.refetch()}
        empty={!customers.isPending && filtered.length === 0} emptyIcon="adm-users" emptyTitle="No hay altas con esos filtros"
        emptyDescription="Crea un cliente nuevo o cambia los filtros de búsqueda.">
        {filtered.length ? <CustomersTable customers={filtered} canRetry={can(member.role, 'customers.create')}
          retrying={retry.isPending ? retry.variables?.id : undefined}
          verifying={storefrontVerification.isPending ? storefrontVerification.variables : undefined}
          ownerSaving={ownerAccess.isPending ? ownerAccess.variables?.id : undefined} onEdit={setEditing}
          onVerifyStorefront={id => storefrontVerification.mutate(id, { onSuccess: setCreated })}
          onOwnerAccess={(id, email) => ownerAccess.mutate({ id, email }, { onSuccess: setCreated })}
          onRetry={(id, storefrontDomain) => retry.mutate({ id, storefrontDomain }, { onSuccess: setCreated })} /> : null}
      </QueryState>
      <AssistedCustomerDialog open={creating} onClose={() => setCreating(false)} onCreated={setCreated} />
      {editing ? <EditCustomerModulesDialog key={editing.id} intake={editing} onClose={() => setEditing(null)} onSaved={setCreated} /> : null}
      <Dialog open={tourOpen} onClose={closeTour} title="Recorrido por el alta de clientes"
        description="Una guía breve que puedes volver a abrir desde Ver recorrido." size="md"
        footer={<Button variant="primary" onClick={closeTour}>Entendido</Button>}>
        <ol className="adm-customer-tour">
          <li><strong>Crea el alta.</strong><span>Registra empresa, propietario, país, moneda, dominio y módulos contratados.</span></li>
          <li><strong>Revisa el perfil.</strong><span>La carga estimada determina Serverless estándar o Relacional escalable.</span></li>
          <li><strong>Completa el acceso.</strong><span>El propietario debe quedar vinculado a una identidad confirmada.</span></li>
          <li><strong>Comprueba la tienda.</strong><span>El dominio operativo y su URL completan el progreso en 8/8.</span></li>
        </ol>
      </Dialog>
    </div>
  );
}

function CreationResult({ intake }: { intake: AssistedCustomerIntake }) {
  const ready = intake.status === 'READY';
  return <Alert tone={ready ? 'green' : 'amber'} role="status" title={ready ? 'Alta creada correctamente' : 'El alta requiere revisión'}>
    <p><strong>{intake.companyName}</strong>: {ready ? 'tenant, empresa, módulos, nodo y tienda activados en DEV compartido.' : 'la solicitud quedó guardada, pero el aprovisionamiento lógico no terminó.'}</p>
    <p>Referencia: <span className="adm-mono">{intake.customerRef}</span>{intake.tenantId ? <> · Tenant: <span className="adm-mono">{intake.tenantId}</span></> : null}</p>
    {!ready && intake.provisioningError ? <p>Error controlado: <span className="adm-mono">{intake.provisioningError}</span>.</p> : null}
  </Alert>;
}

function CustomersTable({ customers, canRetry, retrying, verifying, ownerSaving, onEdit, onOwnerAccess, onRetry, onVerifyStorefront }: { customers: AssistedCustomerIntake[];
  canRetry: boolean; retrying?: string; verifying?: string; ownerSaving?: string; onEdit: (intake: AssistedCustomerIntake) => void;
  onOwnerAccess: (id: string, email: string) => void;
  onRetry: (id: string, storefrontDomain: string | null) => void; onVerifyStorefront: (id: string) => void }) {
  const [domains, setDomains] = useState<Record<string, string>>({});
  const [owners, setOwners] = useState<Record<string, string>>({});
  return <>
    <p className="adm-count" role="status">{customers.length === 1 ? '1 alta' : `${customers.length} altas`}</p>
    <TableWrap label="Altas de clientes">
      <table className="adm-table">
        <thead><tr><th scope="col">Cliente</th><th scope="col">País / moneda</th><th scope="col">Perfil</th><th scope="col">Estado</th><th scope="col">Progreso</th><th scope="col">Creada</th><th scope="col"><span className="adm-sr-only">Acciones</span></th></tr></thead>
        <tbody>{customers.map(customer => {
          const state = STATUS_LABELS[customer.status];
          const domain = domains[customer.id] ?? customer.storefrontDomain ?? '';
          return <tr key={customer.id}>
            <td><strong>{customer.companyName}</strong><span className="adm-cell-sub">{customer.ownerEmail} · <span className="adm-mono">{customer.customerRef}</span></span>
              {customer.tenantId ? <span className="adm-cell-sub">Tenant: <span className="adm-mono">{customer.tenantId}</span></span> : null}</td>
            <td>{customer.countryCode} / {customer.baseCurrencyCode}</td>
            <td>{customer.recommendedProfile === 'STANDARD_SERVERLESS' ? 'Serverless estándar' : 'Relacional escalable'}</td>
            <td><Badge tone={state.tone}>{state.label}</Badge>{customer.provisioningError ? <span className="adm-cell-sub adm-mono">{customer.provisioningError}</span> : null}</td>
            <td><ProvisioningProgress intake={customer} /></td>
            <td className="is-nowrap">{formatDate(customer.createdAt)}</td>
            <td><div className="adm-customer-actions">
              {customer.adminUrl ? <a href={customer.adminUrl} target="_blank" rel="noreferrer">Abrir Admin</a> : null}
              {customer.storefrontUrl ? <a href={customer.storefrontUrl} target="_blank" rel="noreferrer">Abrir Storefront</a>
                : customer.storefrontDomain ? <div><span className="adm-cell-sub">Storefront: dominio sin verificar</span>
                  {canRetry && customer.tenantId ? <Button onClick={() => onVerifyStorefront(customer.id)} loading={verifying === customer.id}>Comprobar dominio</Button> : null}</div> : null}
              {canRetry && customer.status === 'READY' && customer.accessOwnerStatus !== 'ACTIVE' ? <div className="adm-owner-access">
                <Input aria-label={`Propietario de acceso de ${customer.companyName}`} type="email" placeholder="propietario@empresa.com"
                  value={owners[customer.id] ?? customer.accessOwnerEmail ?? ''} onChange={event => setOwners(current => ({ ...current, [customer.id]: event.target.value }))} />
                <Button onClick={() => onOwnerAccess(customer.id, (owners[customer.id] ?? customer.accessOwnerEmail ?? '').trim().toLowerCase())}
                  loading={ownerSaving === customer.id}>{customer.accessOwnerStatus === 'PENDING_FIRST_ACCESS' ? 'Comprobar y activar' : 'Vincular propietario'}</Button>
                {customer.accessOwnerStatus === 'PENDING_FIRST_ACCESS' ? <span className="adm-cell-sub">El usuario debe aceptar la invitación, definir su contraseña e iniciar sesión. Después pulsa Comprobar y activar.</span> : null}
              </div> : customer.accessOwnerStatus === 'ACTIVE' ? <span className="adm-cell-sub">Propietario activo: {customer.accessOwnerEmail}</span> : null}
              {canRetry && customer.status === 'ACTION_REQUIRED' ? <div className="adm-retry-domain">
              {!customer.storefrontDomain ? <Input aria-label={`Dominio de ${customer.companyName}`} placeholder="salascorreia.pt" value={domain} onChange={event => setDomains(current => ({ ...current, [customer.id]: event.target.value }))} /> : null}
              {!customer.tenantId ? <Button onClick={() => onEdit(customer)}>Editar módulos</Button> : null}
              <Button onClick={() => onRetry(customer.id, domain.trim().toLowerCase().replace(/^https?:\/\//, '').replace(/\/$/, '') || null)} loading={retrying === customer.id}>{customer.storefrontDomain ? 'Reintentar' : 'Guardar y reintentar'}</Button>
              </div> : null}</div></td>
          </tr>;
        })}</tbody>
      </table>
    </TableWrap>
  </>;
}

function ProvisioningProgress({ intake }: { intake: AssistedCustomerIntake }) {
  const logicalReady = Boolean(intake.tenantId && intake.companyId && intake.installationId);
  const ecommerce = intake.modules.includes('digital_sales.ecommerce');
  const domainReady = !ecommerce || Boolean(intake.storefrontDomain);
  const storefrontReady = !ecommerce || intake.dnsStatus?.trim().toUpperCase() === 'ACTIVE' || Boolean(intake.storefrontUrl);
  const completed = intake.status === 'READY' ? (storefrontReady ? 8 : 7) : 1 + Number(domainReady) + (logicalReady ? 2 : 0);
  const current = !domainReady ? 'Dominio de tienda' : !logicalReady ? 'Tenant, empresa e instalación'
    : intake.status === 'READY' && !storefrontReady ? 'DNS y certificado público'
      : intake.status === 'READY' ? 'Aprovisionamiento completado' : 'Plan de infraestructura';
  const tone = intake.status === 'ACTION_REQUIRED' ? 'error' : intake.status === 'PROVISIONING' ? 'working'
    : intake.status === 'READY' && storefrontReady ? 'complete' : 'pending';
  return <div className="adm-progress-compact" data-state={tone} aria-label={`Progreso de ${intake.companyName}: ${completed} de 8, ${current}`}>
    <div className="adm-progress-summary"><strong>{completed}/8</strong><span>{current}</span></div>
    <div className="adm-progress-track" role="progressbar" aria-valuemin={0} aria-valuemax={8} aria-valuenow={completed}>
      <span style={{ width: `${completed * 12.5}%` }} />
    </div>
  </div>;
}
