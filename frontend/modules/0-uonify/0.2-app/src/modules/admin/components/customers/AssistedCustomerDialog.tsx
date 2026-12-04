import { useState, type FormEvent } from 'react';
import { errorMessage } from '@/shared/api/client';
import { Alert, Button, Checkbox, Dialog, Field, Input, Select } from '@/shared/ui';
import { useAssistedCustomerCreate, useAssistedCustomerEvaluation } from '../../hooks/useCustomers';
import type { AssistedCustomerInput, AssistedCustomerIntake, CustomerAssessmentInput } from '../../model/types';

const MODULES = [
  ['digital_sales.ecommerce', 'E-commerce'], ['erp.catalog', 'Catálogo'],
  ['erp.inventory', 'Inventario'], ['erp.operations', 'Operaciones'],
  ['erp.finance', 'Finanzas'], ['erp.transport', 'Transporte'],
  ['crm', 'CRM'], ['marketing', 'Marketing'], ['productivity', 'Productividad'],
  ['pos', 'Punto de venta'], ['services', 'Servicios'],
  ['agent_center', 'Centro de Agentes'], ['studio', 'Estudio'],
] as const;

const COUNTRIES = [
  { value: 'PT', label: 'Portugal', currency: 'EUR', timezone: 'Europe/Lisbon', locale: 'pt-PT' },
  { value: 'ES', label: 'España', currency: 'EUR', timezone: 'Europe/Madrid', locale: 'es-ES' },
  { value: 'VE', label: 'Venezuela', currency: 'VES', timezone: 'America/Caracas', locale: 'es-VE' },
  { value: 'BR', label: 'Brasil', currency: 'BRL', timezone: 'America/Sao_Paulo', locale: 'pt-BR' },
  { value: 'CO', label: 'Colombia', currency: 'COP', timezone: 'America/Bogota', locale: 'es-CO' },
  { value: 'MX', label: 'México', currency: 'MXN', timezone: 'America/Mexico_City', locale: 'es-MX' },
  { value: 'US', label: 'Estados Unidos', currency: 'USD', timezone: 'America/New_York', locale: 'en-US' },
] as const;
const CURRENCIES = [['EUR', 'Euro (EUR)'], ['VES', 'Bolívar (VES)'], ['USD', 'Dólar estadounidense (USD)'], ['BRL', 'Real brasileño (BRL)'], ['COP', 'Peso colombiano (COP)'], ['MXN', 'Peso mexicano (MXN)']] as const;
const TIMEZONES = [['Europe/Lisbon', 'Lisboa'], ['Europe/Madrid', 'Madrid'], ['America/Caracas', 'Caracas'], ['America/Sao_Paulo', 'São Paulo'], ['America/Bogota', 'Bogotá'], ['America/Mexico_City', 'Ciudad de México'], ['America/New_York', 'Nueva York']] as const;
const LOCALES = [['pt-PT', 'Português (Portugal)'], ['es-ES', 'Español (España)'], ['es-VE', 'Español (Venezuela)'], ['pt-BR', 'Português (Brasil)'], ['es-CO', 'Español (Colombia)'], ['es-MX', 'Español (México)'], ['en-US', 'English (United States)']] as const;

const EMPTY_ASSESSMENT: CustomerAssessmentInput = {
  monthlyOrders: 0, skuCount: 0, storeCount: 1, nodeCount: 1,
  integrationCount: 0, concurrentUsers: 1, annualGrowthPercent: 20,
  requiresDedicatedIsolation: false, requiresAdvancedReporting: false,
};

const EMPTY: AssistedCustomerInput = {
  companyName: '', ownerName: '', ownerEmail: '', accessOwnerEmail: '', storefrontDomain: '', countryCode: 'PT',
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
  const evaluation = useAssistedCustomerEvaluation(draft.modules, draft.assessment);
  const field = (key: keyof CustomerAssessmentInput, value: number | boolean) =>
    setDraft(current => ({ ...current, assessment: { ...current.assessment, [key]: value } }));
  const number = (key: keyof CustomerAssessmentInput, value: string) =>
    field(key, Math.max(0, Number.parseInt(value || '0', 10) || 0));
  const toggleModule = (code: string, checked: boolean) => setDraft(current => ({
    ...current,
    modules: checked ? [...new Set([...current.modules, code])] : current.modules.filter(item => item !== code),
  }));
  const selectCountry = (countryCode: string) => {
    const country = COUNTRIES.find(item => item.value === countryCode);
    if (!country) return;
    setDraft(current => ({ ...current, countryCode, baseCurrencyCode: country.currency,
      timezone: country.timezone, locale: country.locale }));
  };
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
        storefrontDomain: draft.storefrontDomain?.trim().toLowerCase().replace(/^https?:\/\//, '').replace(/\/$/, '') || null,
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
      footer={<><Button onClick={close} disabled={create.isPending}>Cancelar</Button><Button form="assisted-customer" type="submit" variant="primary" loading={create.isPending} disabled={evaluation.isPending || evaluation.isError}>Crear alta</Button></>}>
      <form id="assisted-customer" className="adm-assisted-form" onSubmit={submit}>
        {problem ? <Alert tone="red" role="alert" title="No se pudo crear el alta">{problem}</Alert> : null}
        <fieldset className="adm-assisted-section">
          <legend>Cliente, contacto y acceso</legend>
          <div className="adm-form-grid">
            <Field label="Empresa"><Input required minLength={2} maxLength={150} value={draft.companyName} onChange={e => setDraft({ ...draft, companyName: e.target.value })} /></Field>
            <Field label="Persona responsable"><Input required minLength={2} maxLength={150} value={draft.ownerName} onChange={e => setDraft({ ...draft, ownerName: e.target.value })} /></Field>
            <Field label="Correo de contacto comercial" hint="Se usa para comunicaciones sobre el alta y el contrato."><Input required type="email" maxLength={254} value={draft.ownerEmail} onChange={e => setDraft({ ...draft, ownerEmail: e.target.value })} /></Field>
            <Field label="Correo del propietario de acceso" hint="Usuario que administrará esta empresa. Debe iniciar sesión en MasterERP antes de poder activarlo."><Input required type="email" maxLength={254} value={draft.accessOwnerEmail} onChange={e => setDraft({ ...draft, accessOwnerEmail: e.target.value })} /></Field>
            <Field label="Dominio de la tienda" hint="Escribe solo el dominio, sin https://. Para Salas Correia: salascorreia.pt. Guardarlo no cambia el DNS todavía."><Input required={draft.modules.includes('digital_sales.ecommerce')} type="text" inputMode="url" placeholder="salascorreia.pt" maxLength={253} value={draft.storefrontDomain ?? ''} onChange={e => setDraft({ ...draft, storefrontDomain: e.target.value })} /></Field>
            <Field label="País"><Select required value={draft.countryCode} options={COUNTRIES.map(({ value, label }) => ({ value, label }))} onChange={e => selectCountry(e.target.value)} /></Field>
            <Field label="Moneda base" hint="Moneda principal de precios, pedidos e informes."><Select required value={draft.baseCurrencyCode} options={CURRENCIES.map(([value, label]) => ({ value, label }))} onChange={e => setDraft({ ...draft, baseCurrencyCode: e.target.value })} /></Field>
            <Field label="Zona horaria" hint="Determina las horas de pedidos, cierres y reportes."><Select required value={draft.timezone} options={TIMEZONES.map(([value, label]) => ({ value, label }))} onChange={e => setDraft({ ...draft, timezone: e.target.value })} /></Field>
            <Field label="Idioma y región"><Select required value={draft.locale} options={LOCALES.map(([value, label]) => ({ value, label }))} onChange={e => setDraft({ ...draft, locale: e.target.value })} /></Field>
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
            <NumberField label="Usuarios concurrentes" min={1} value={draft.assessment.concurrentUsers} onChange={value => number('concurrentUsers', value)} />
            <NumberField label="Crecimiento anual previsto (%)" value={draft.assessment.annualGrowthPercent} onChange={value => number('annualGrowthPercent', value)} />
          </div>
          <div className="adm-check-stack">
            <div><Checkbox label="El contrato o la regulación exige recursos exclusivos" checked={draft.assessment.requiresDedicatedIsolation} onCheckedChange={value => field('requiresDedicatedIsolation', value)} /><p className="adm-check-help">Actívalo solo con evidencia contractual, regulatoria, de residencia o recuperación. El alta quedará pendiente de revisión y no aprovisionará recursos automáticamente.</p></div>
          </div>
        </fieldset>
        <InstallationDecision evaluation={evaluation.data} pending={evaluation.isPending} failed={evaluation.isError} />
      </form>
    </Dialog>
  );
}

function InstallationDecision({ evaluation, pending, failed }: {
  evaluation?: import('../../model/types').InstallationEvaluation; pending: boolean; failed: boolean;
}) {
  if (pending) return <Alert tone="info" title="Calculando arquitectura">Validamos módulos, capacidad y aislamiento.</Alert>;
  if (failed || !evaluation) return <Alert tone="red" title="No se pudo evaluar la arquitectura">No se creará el alta hasta obtener una decisión válida.</Alert>;
  const profile = evaluation.profile === 'STANDARD_SERVERLESS' ? 'Serverless estándar' : 'Relacional escalable';
  const isolation = evaluation.isolation === 'POOLED' ? 'Compartido dentro de esta instalación' : 'Recursos exclusivos';
  return <Alert tone={evaluation.reviewRequired ? 'amber' : 'green'} title="Decisión automática de arquitectura">
    <p><strong>{profile}</strong> · {isolation}</p>
    <ul>{evaluation.reasons.map(reason => <li key={reason}>{reason}</li>)}</ul>
    {evaluation.blockers.length ? <><p><strong>Revisión necesaria antes de aprovisionar:</strong></p><ul>{evaluation.blockers.map(blocker => <li key={blocker}>{blocker}</li>)}</ul></> : <p>Lista para continuar automáticamente después de verificar AWS y GitHub.</p>}
  </Alert>;
}

function NumberField({ label, hint, value, min = 0, onChange }: { label: string; hint?: string; value: number; min?: number; onChange: (value: string) => void }) {
  return <Field label={label} hint={hint}><Input required type="number" min={min} step="1" value={String(value)} onChange={event => onChange(event.target.value)} /></Field>;
}
