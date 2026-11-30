import { useState, type FormEvent } from 'react';
import { errorMessage } from '@/shared/api/client';
import { Alert, Button, Checkbox, Dialog, Field, Input } from '@/shared/ui';
import { useAssistedCustomerCreate } from '../../hooks/useCustomers';
import type { AssistedCustomerInput, AssistedCustomerIntake, CustomerAssessmentInput } from '../../model/types';

const MODULES = [
  ['digital_sales.ecommerce', 'E-commerce'], ['erp.catalog', 'Catálogo'],
  ['erp.inventory', 'Inventario'], ['erp.operations', 'Operaciones'],
  ['erp.finance', 'Finanzas'], ['erp.transport', 'Transporte'],
  ['crm', 'CRM'], ['marketing', 'Marketing'], ['productivity', 'Productividad'],
  ['pos', 'Punto de venta'], ['services', 'Servicios'],
  ['agent_center', 'Centro de Agentes'], ['studio', 'Estudio'],
] as const;

const EMPTY_ASSESSMENT: CustomerAssessmentInput = {
  monthlyOrders: 0, skuCount: 0, storeCount: 1, nodeCount: 1,
  integrationCount: 0, concurrentUsers: 1, annualGrowthPercent: 20,
  requiresDedicatedIsolation: false, requiresAdvancedReporting: false,
};

const EMPTY: AssistedCustomerInput = {
  companyName: '', ownerName: '', ownerEmail: '', countryCode: 'PT',
  baseCurrencyCode: 'EUR', timezone: 'Europe/Lisbon', locale: 'pt-PT',
  modules: ['digital_sales.ecommerce'], assessment: EMPTY_ASSESSMENT,
};

interface Props {
  open: boolean;
  onClose: () => void;
  onCreated: (intake: AssistedCustomerIntake) => void;
}

export function AssistedCustomerDialog({ open, onClose, onCreated }: Props) {
  const [draft, setDraft] = useState<AssistedCustomerInput>(EMPTY);
  const [problem, setProblem] = useState('');
  const create = useAssistedCustomerCreate();
  const field = (key: keyof CustomerAssessmentInput, value: number | boolean) =>
    setDraft(current => ({ ...current, assessment: { ...current.assessment, [key]: value } }));
  const number = (key: keyof CustomerAssessmentInput, value: string) =>
    field(key, Math.max(0, Number.parseInt(value || '0', 10) || 0));
  const toggleModule = (code: string, checked: boolean) => setDraft(current => ({
    ...current,
    modules: checked ? [...new Set([...current.modules, code])] : current.modules.filter(item => item !== code),
  }));
  const close = () => {
    if (create.isPending) return;
    setDraft(EMPTY);
    setProblem('');
    onClose();
  };
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setProblem('');
    if (!draft.modules.length) {
      setProblem('Selecciona al menos un módulo contratado.');
      return;
    }
    try {
      const intake = await create.mutateAsync({
        ...draft,
        companyName: draft.companyName.trim(), ownerName: draft.ownerName.trim(),
        ownerEmail: draft.ownerEmail.trim().toLowerCase(), countryCode: draft.countryCode.trim().toUpperCase(),
      });
      onCreated(intake);
      close();
    } catch (reason) {
      setProblem(errorMessage(reason));
    }
  };
  return (
    <Dialog open={open} onClose={close} title="Alta asistida de cliente" size="xl"
      description="Crea el tenant, la empresa y la instalación lógica. La infraestructura AWS y la activación de módulos se ejecutan después de aprobar el plan."
      footer={<><Button onClick={close} disabled={create.isPending}>Cancelar</Button><Button form="assisted-customer" type="submit" variant="primary" loading={create.isPending}>Crear alta</Button></>}>
      <form id="assisted-customer" className="adm-assisted-form" onSubmit={submit}>
        {problem ? <Alert tone="red" role="alert" title="No se pudo crear el alta">{problem}</Alert> : null}
        <fieldset className="adm-assisted-section">
          <legend>Cliente y contacto</legend>
          <div className="adm-form-grid">
            <Field label="Empresa"><Input required minLength={2} maxLength={150} value={draft.companyName} onChange={e => setDraft({ ...draft, companyName: e.target.value })} /></Field>
            <Field label="Persona responsable"><Input required minLength={2} maxLength={150} value={draft.ownerName} onChange={e => setDraft({ ...draft, ownerName: e.target.value })} /></Field>
            <Field label="Correo de la persona responsable"><Input required type="email" maxLength={254} value={draft.ownerEmail} onChange={e => setDraft({ ...draft, ownerEmail: e.target.value })} /></Field>
            <Field label="País (ISO, 2 letras)"><Input required minLength={2} maxLength={2} value={draft.countryCode} onChange={e => setDraft({ ...draft, countryCode: e.target.value })} /></Field>
            <Field label="Moneda base"><Input required minLength={3} maxLength={3} value={draft.baseCurrencyCode} onChange={e => setDraft({ ...draft, baseCurrencyCode: e.target.value })} /></Field>
            <Field label="Zona horaria"><Input required maxLength={60} value={draft.timezone} onChange={e => setDraft({ ...draft, timezone: e.target.value })} /></Field>
            <Field label="Idioma y región"><Input required pattern="[a-z]{2}-[A-Z]{2}" value={draft.locale} onChange={e => setDraft({ ...draft, locale: e.target.value })} /></Field>
          </div>
        </fieldset>
        <fieldset className="adm-assisted-section">
          <legend>Módulos contratados</legend>
          <p>Plataforma Base se incluye siempre. Marca únicamente lo acordado con el cliente.</p>
          <div className="adm-check-grid">
            {MODULES.map(([code, label]) => <Checkbox key={code} label={label} checked={draft.modules.includes(code)} onCheckedChange={checked => toggleModule(code, checked)} />)}
          </div>
        </fieldset>
        <fieldset className="adm-assisted-section">
          <legend>Evaluación de capacidad</legend>
          <div className="adm-form-grid">
            <NumberField label="Pedidos al mes" value={draft.assessment.monthlyOrders} onChange={value => number('monthlyOrders', value)} />
            <NumberField label="Cantidad de SKU" value={draft.assessment.skuCount} onChange={value => number('skuCount', value)} />
            <NumberField label="Tiendas" min={1} value={draft.assessment.storeCount} onChange={value => number('storeCount', value)} />
            <NumberField label="Nodos" min={1} value={draft.assessment.nodeCount} onChange={value => number('nodeCount', value)} />
            <NumberField label="Integraciones" value={draft.assessment.integrationCount} onChange={value => number('integrationCount', value)} />
            <NumberField label="Usuarios concurrentes" min={1} value={draft.assessment.concurrentUsers} onChange={value => number('concurrentUsers', value)} />
            <NumberField label="Crecimiento anual previsto (%)" value={draft.assessment.annualGrowthPercent} onChange={value => number('annualGrowthPercent', value)} />
          </div>
          <div className="adm-check-stack">
            <Checkbox label="Requiere aislamiento dedicado" checked={draft.assessment.requiresDedicatedIsolation} onCheckedChange={value => field('requiresDedicatedIsolation', value)} />
            <Checkbox label="Requiere reporting avanzado, conciliación o consultas ad hoc" checked={draft.assessment.requiresAdvancedReporting} onCheckedChange={value => field('requiresAdvancedReporting', value)} />
          </div>
        </fieldset>
      </form>
    </Dialog>
  );
}

function NumberField({ label, value, min = 0, onChange }: { label: string; value: number; min?: number; onChange: (value: string) => void }) {
  return <Field label={label}><Input required type="number" min={min} step="1" value={String(value)} onChange={event => onChange(event.target.value)} /></Field>;
}
