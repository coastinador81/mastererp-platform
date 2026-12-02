import { useState, type FormEvent } from 'react';
import { Alert, Button, Checkbox, Field, Input } from '@/shared/ui';
import type { CapacityAssessment } from '../../model/controlPlane';
import { PROFILE_LABELS, statusLabel } from './controlLabels';

interface Props {
  assessment: CapacityAssessment | null;
  companyId: string;
  installationId: string;
  canReview: boolean;
  pending: boolean;
  error: unknown;
  onSubmit(input: CapacityAssessment['answers'] & { companyId: string; installationId: string }): void;
}

const number = (value: string) => Math.max(0, Number.parseInt(value, 10) || 0);

export function AssessmentPanel({ assessment, companyId, installationId, canReview, pending, error, onSubmit }: Props) {
  const [orders, setOrders] = useState('1000');
  const [skus, setSkus] = useState('5000');
  const [stores, setStores] = useState('1');
  const [nodes, setNodes] = useState('1');
  const [finance, setFinance] = useState(false);
  const [reporting, setReporting] = useState(false);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    onSubmit({ installationId, companyId, monthlyOrders: number(orders), catalogSkus: number(skus), stores: number(stores), nodes: number(nodes), requiresFinance: finance, relationalReporting: reporting });
  };
  return <section className="adm-panel">
    <div className="adm-panel-head"><div><h2>Evaluación de capacidad</h2><p>El servidor recomienda el perfil; la interfaz no lo decide ni concede permisos.</p></div></div>
    {assessment ? <dl className="adm-facts">
      <div><dt>Estado</dt><dd>{statusLabel(assessment.status)}</dd></div>
      <div><dt>Recomendación</dt><dd>{assessment.recommendedProfile ? PROFILE_LABELS[assessment.recommendedProfile] : 'Pendiente'}</dd></div>
      <div><dt>Versión</dt><dd>{assessment.version}</dd></div>
    </dl> : canReview ? <form className="adm-form" onSubmit={submit}>
      <div className="adm-form-row">
        <Field label="Pedidos mensuales" htmlFor="assessment-orders"><Input id="assessment-orders" inputMode="numeric" value={orders} onChange={e => setOrders(e.target.value)} required /></Field>
        <Field label="Productos o SKU" htmlFor="assessment-skus"><Input id="assessment-skus" inputMode="numeric" value={skus} onChange={e => setSkus(e.target.value)} required /></Field>
        <Field label="Tiendas" htmlFor="assessment-stores"><Input id="assessment-stores" inputMode="numeric" value={stores} onChange={e => setStores(e.target.value)} required /></Field>
        <Field label="Nodos" htmlFor="assessment-nodes"><Input id="assessment-nodes" inputMode="numeric" value={nodes} onChange={e => setNodes(e.target.value)} required /></Field>
      </div>
      <Checkbox checked={finance} onCheckedChange={setFinance} label="Incluye Finanzas completa" />
      <Checkbox checked={reporting} onCheckedChange={setReporting} label="Necesita reporting relacional o conciliación avanzada" />
      {error ? <Alert tone="red" role="alert" title="No se pudo evaluar">Revisa los datos e inténtalo de nuevo.</Alert> : null}
      <div className="adm-actions-row"><Button variant="primary" type="submit" loading={pending}>Evaluar instalación</Button></div>
    </form> : <p className="adm-inline-note">Tu rol permite consultar la evaluación, pero no iniciarla.</p>}
  </section>;
}
