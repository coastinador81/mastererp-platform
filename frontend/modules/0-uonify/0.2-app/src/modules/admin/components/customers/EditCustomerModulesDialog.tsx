import { useState, type FormEvent } from 'react';
import { errorMessage } from '@/shared/api/client';
import { Alert, Button, Checkbox, Dialog } from '@/shared/ui';
import { useAssistedCustomerModulesUpdate } from '../../hooks/useCustomers';
import type { AssistedCustomerIntake } from '../../model/types';

const MODULES = [
  ['digital_sales.ecommerce', 'E-commerce'], ['erp.catalog', 'Catálogo'],
  ['erp.inventory', 'Inventario'], ['erp.operations', 'Operaciones'],
  ['erp.finance', 'Finanzas'], ['erp.transport', 'Transporte'],
  ['crm', 'CRM'], ['marketing', 'Marketing'], ['productivity', 'Productividad'],
  ['pos', 'Punto de venta'], ['services', 'Servicios'],
  ['agent_center', 'Centro de Agentes'], ['studio', 'Estudio'],
] as const;

export function EditCustomerModulesDialog({ intake, onClose, onSaved }: {
  intake: AssistedCustomerIntake;
  onClose: () => void;
  onSaved: (intake: AssistedCustomerIntake) => void;
}) {
  const [modules, setModules] = useState<string[]>(intake.modules);
  const [problem, setProblem] = useState('');
  const update = useAssistedCustomerModulesUpdate();
  const toggle = (code: string, checked: boolean) => setModules(current =>
    checked ? [...new Set([...current, code])] : current.filter(item => item !== code));
  const close = () => { if (!update.isPending) { setProblem(''); onClose(); } };
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!modules.length) { setProblem('Selecciona al menos un módulo contratado.'); return; }
    setProblem('');
    try { onSaved(await update.mutateAsync({ id: intake.id, modules })); close(); }
    catch (reason) { setProblem(errorMessage(reason)); }
  };
  return <Dialog open onClose={close} title="Editar módulos contratados"
    description="Al guardar se recalcula el perfil recomendado. El alta no se reintenta automáticamente."
    footer={<><Button onClick={close} disabled={update.isPending}>Cancelar</Button><Button form="edit-customer-modules" type="submit" variant="primary" loading={update.isPending}>Guardar cambios</Button></>}>
    <form id="edit-customer-modules" onSubmit={submit}>
      {problem ? <Alert tone="red" role="alert" title="No se pudieron guardar los cambios">{problem}</Alert> : null}
      <p><strong>{intake.companyName}</strong></p>
      <div className="adm-check-grid">
        {MODULES.map(([code, label]) => <Checkbox key={code} label={label} checked={modules.includes(code)} onCheckedChange={checked => toggle(code, checked)} />)}
      </div>
    </form>
  </Dialog>;
}
