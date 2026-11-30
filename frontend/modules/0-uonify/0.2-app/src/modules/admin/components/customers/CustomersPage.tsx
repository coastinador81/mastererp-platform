import { useMemo, useState } from 'react';
import { Alert, Badge, Button, Field, Input, Select } from '@/shared/ui';
import { useAdminMember } from '../../hooks/useAdminSession';
import { useAssistedCustomerRetry, useAssistedCustomers } from '../../hooks/useCustomers';
import { formatDate } from '../../model/format';
import { can } from '../../model/permissions';
import type { AssistedCustomerIntake } from '../../model/types';
import { PageHeader, QueryState, TableWrap } from '../common/PageParts';
import { AssistedCustomerDialog } from './AssistedCustomerDialog';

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

export function CustomersPage() {
  const member = useAdminMember();
  const [creating, setCreating] = useState(false);
  const [created, setCreated] = useState<AssistedCustomerIntake | null>(null);
  const [query, setQuery] = useState('');
  const [status, setStatus] = useState('');
  const customers = useAssistedCustomers();
  const retry = useAssistedCustomerRetry();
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
        actions={can(member.role, 'customers.create') ? <Button variant="primary" icon="plus" onClick={() => setCreating(true)}>Nuevo cliente</Button> : null} />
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
          retrying={retry.variables?.id} onRetry={(id, storefrontDomain) => retry.mutate({ id, storefrontDomain }, { onSuccess: setCreated })} /> : null}
      </QueryState>
      <AssistedCustomerDialog open={creating} onClose={() => setCreating(false)} onCreated={setCreated} />
    </div>
  );
}

function CreationResult({ intake }: { intake: AssistedCustomerIntake }) {
  const ready = intake.status === 'READY';
  return <Alert tone={ready ? 'green' : 'amber'} role="status" title={ready ? 'Alta creada correctamente' : 'El alta requiere revisión'}>
    <p><strong>{intake.companyName}</strong>: {ready ? 'tenant, empresa e instalación lógica creados.' : 'la solicitud quedó guardada, pero el aprovisionamiento lógico no terminó.'}</p>
    <p>Referencia: <span className="adm-mono">{intake.customerRef}</span>{intake.tenantId ? <> · Tenant: <span className="adm-mono">{intake.tenantId}</span></> : null}</p>
    {!ready && intake.provisioningError ? <p>Error controlado: <span className="adm-mono">{intake.provisioningError}</span>.</p> : null}
    <ProvisioningProgress intake={intake} />
  </Alert>;
}

function CustomersTable({ customers, canRetry, retrying, onRetry }: { customers: AssistedCustomerIntake[];
  canRetry: boolean; retrying?: string; onRetry: (id: string, storefrontDomain: string | null) => void }) {
  const [domains, setDomains] = useState<Record<string, string>>({});
  return <>
    <p className="adm-count" role="status">{customers.length === 1 ? '1 alta' : `${customers.length} altas`}</p>
    <TableWrap label="Altas de clientes">
      <table className="adm-table">
        <thead><tr><th scope="col">Cliente</th><th scope="col">País / moneda</th><th scope="col">Perfil</th><th scope="col">Estado</th><th scope="col">Creada</th><th scope="col"><span className="adm-sr-only">Acciones</span></th></tr></thead>
        {customers.map(customer => {
          const state = STATUS_LABELS[customer.status];
          const domain = domains[customer.id] ?? customer.storefrontDomain ?? '';
          return <tbody key={customer.id} className="adm-customer-group"><tr>
            <td><strong>{customer.companyName}</strong><span className="adm-cell-sub">{customer.ownerEmail} · <span className="adm-mono">{customer.customerRef}</span></span>
              {customer.tenantId ? <span className="adm-cell-sub">Tenant: <span className="adm-mono">{customer.tenantId}</span></span> : null}</td>
            <td>{customer.countryCode} / {customer.baseCurrencyCode}</td>
            <td>{customer.recommendedProfile === 'STANDARD_SERVERLESS' ? 'Serverless estándar' : 'Relacional escalable'}</td>
            <td><Badge tone={state.tone}>{state.label}</Badge>{customer.provisioningError ? <span className="adm-cell-sub adm-mono">{customer.provisioningError}</span> : null}</td>
            <td className="is-nowrap">{formatDate(customer.createdAt)}</td>
            <td>{canRetry && customer.status === 'ACTION_REQUIRED' ? <div className="adm-retry-domain">
              {!customer.storefrontDomain ? <Input aria-label={`Dominio de ${customer.companyName}`} placeholder="salascorreia.pt" value={domain} onChange={event => setDomains(current => ({ ...current, [customer.id]: event.target.value }))} /> : null}
              <Button onClick={() => onRetry(customer.id, domain.trim().toLowerCase().replace(/^https?:\/\//, '').replace(/\/$/, '') || null)} loading={retrying === customer.id}>{customer.storefrontDomain ? 'Reintentar' : 'Guardar y reintentar'}</Button>
            </div> : null}</td>
          </tr><tr className="adm-progress-row"><td colSpan={6}><ProvisioningProgress intake={customer} /></td></tr></tbody>;
        })}
      </table>
    </TableWrap>
  </>;
}

function ProvisioningProgress({ intake }: { intake: AssistedCustomerIntake }) {
  const logicalReady = Boolean(intake.tenantId && intake.companyId && intake.installationId);
  const working = intake.status === 'PROVISIONING';
  const failed = intake.status === 'ACTION_REQUIRED';
  const steps = [
    ['Solicitud guardada', 'done', 'Datos comerciales y evaluación registrados.'],
    ['Dominio de tienda', intake.storefrontDomain ? 'done' : 'pending', intake.storefrontDomain ?? 'Pendiente de indicar.'],
    ['Tenant, empresa e instalación', logicalReady ? 'done' : working ? 'working' : failed ? 'error' : 'pending', logicalReady ? 'Identificadores creados por el plano de control.' : failed ? 'El plano de control requiere reintento.' : 'Esperando al plano de control.'],
    ['Módulos contratados', logicalReady ? 'done' : 'pending', logicalReady ? 'Selección registrada para el tenant.' : 'Se registra junto con el tenant.'],
    ['Plan de infraestructura', 'pending', 'No iniciado: requiere generar y aprobar el plan de recursos.'],
    ['Base de datos y almacenamiento', 'pending', 'No iniciados: se crearán únicamente después de aprobar el plan.'],
    ['Servicios, secretos y conectividad', 'pending', 'No iniciados: API, permisos y conexiones todavía no se están desplegando.'],
    ['DNS, certificado y Storefront', 'pending', 'No iniciados: publicación posterior al despliegue y sus pruebas de salud.'],
  ] as const;
  return <ol className="adm-provisioning-progress" aria-label={`Progreso de ${intake.companyName}`}>
    {steps.map(([label, state, detail]) => <li key={label} data-state={state}><span className="adm-progress-dot" aria-hidden="true" /><div><strong>{label}</strong><span>{detail}</span></div></li>)}
  </ol>;
}
