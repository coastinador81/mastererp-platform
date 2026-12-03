import { useState } from 'react';
import { Badge, Button, Stepper, Textarea } from '@/shared/ui';
import type { CustomerInstallationSummary } from '../../model/controlPlane';
import { controlStep, PROFILE_LABELS, statusLabel, statusTone } from './controlLabels';

interface Props {
  installation: CustomerInstallationSummary;
  canApprove: boolean;
  pending: boolean;
  onPlanDecision(input: { planId: string; decision: 'APPROVED' | 'REJECTED'; reason: string; version: number }): void;
}

const STEPS = ['Alta', 'Conexión AWS', 'Evaluación', 'Aprobación', 'Aprovisionamiento', 'Validación', 'Activo'].map(label => ({ label }));

export function InstallationOverview({ installation, canApprove, pending, onPlanDecision }: Props) {
  const [reason, setReason] = useState('Revisado contra la evaluación y los módulos contratados.');
  const pendingPlan = installation.plans.find(plan => plan.status === 'AWAITING_APPROVAL');
  const readiness = installation.activationReadiness ?? {
    ready: false,
    missing_connections: ['AWS', 'GITHUB'],
    missing_repositories: ['PLATFORM', 'INFRASTRUCTURE', 'DATABASE', 'DOCUMENTATION'],
    missing_evidence: ['FUNCTIONAL', 'ISOLATION', 'BACKUP_RESTORE', 'ACCESS'],
    deployment_succeeded: false,
  };
  const pendingRequirements = [
    ...readiness.missing_connections.map(value => `Conexión ${value}`),
    ...readiness.missing_repositories.map(value => `Repositorio ${value}`),
    ...readiness.missing_evidence.map(value => `Validación ${value}`),
    ...(!readiness.deployment_succeeded ? ['Despliegue exitoso'] : []),
  ];
  return <>
    <section className="adm-panel">
      <div className="adm-panel-head">
        <div><h2>{installation.reference}</h2><p>{installation.environment} · {installation.region}</p></div>
        <Badge tone={statusTone(installation.status)}>{statusLabel(installation.status)}</Badge>
      </div>
      <Stepper steps={STEPS} current={controlStep(installation.status)} aria-label="Progreso de la instalación" />
      <dl className="adm-facts">
        <div><dt>Perfil</dt><dd>{installation.profile ? PROFILE_LABELS[installation.profile] : 'Pendiente de evaluación'}</dd></div>
        <div><dt>Cuenta AWS</dt><dd>{installation.connection?.accountLabel ?? 'Sin conectar'}</dd></div>
        <div><dt>Conexión NEXUS</dt><dd>{installation.connection ? statusLabel(installation.connection.status) : 'Pendiente'}</dd></div>
        <div><dt>Versión</dt><dd>{installation.version}</dd></div>
      </dl>
    </section>
    <section className="adm-panel">
      <div className="adm-panel-head"><div><h2>Requisitos de activación</h2><p>El backend impide activar mientras falte una verificación real.</p></div><Badge tone={readiness.ready ? 'green' : 'amber'}>{readiness.ready ? 'Listo' : 'Pendiente'}</Badge></div>
      {pendingRequirements.length ? <ul className="adm-timeline">{pendingRequirements.map(item => <li key={item}><strong>{item}</strong></li>)}</ul> : <p className="adm-inline-note">Conexiones, repositorios, despliegue y evidencias verificados.</p>}
    </section>
    <section className="adm-panel">
      <div className="adm-panel-head"><div><h2>Plan y aprobación</h2><p>La decisión queda ligada a la huella exacta del manifiesto.</p></div></div>
      {pendingPlan ? <>
        <dl className="adm-facts">
          <div><dt>Plan</dt><dd>Versión {pendingPlan.version}</dd></div>
          <div><dt>Perfil</dt><dd>{PROFILE_LABELS[pendingPlan.profile]}</dd></div>
          <div><dt>Estado</dt><dd>{statusLabel(pendingPlan.status)}</dd></div>
        </dl>
        {canApprove ? <>
          <label className="pim-label" htmlFor={`plan-reason-${pendingPlan.id}`}>Motivo de la decisión</label>
          <Textarea id={`plan-reason-${pendingPlan.id}`} value={reason} onChange={event => setReason(event.target.value)} rows={3} />
          <div className="adm-actions-row">
            <Button variant="danger" disabled={reason.trim().length < 3 || pending} onClick={() => onPlanDecision({ planId: pendingPlan.id, decision: 'REJECTED', reason, version: pendingPlan.optimisticVersion })}>Rechazar</Button>
            <Button variant="primary" loading={pending} disabled={reason.trim().length < 3} onClick={() => onPlanDecision({ planId: pendingPlan.id, decision: 'APPROVED', reason, version: pendingPlan.optimisticVersion })}>Aprobar plan</Button>
          </div>
        </> : <p className="adm-inline-note">Solo un superadmin puede aprobar o rechazar el plan.</p>}
      </> : <p className="adm-inline-note">No hay un plan pendiente de aprobación.</p>}
    </section>
    <section className="adm-panel">
      <div className="adm-panel-head"><div><h2>Historial de aprovisionamiento</h2><p>Intentos idempotentes y recibos sanitizados del control plane.</p></div></div>
      {installation.runs.length ? <ul className="adm-timeline">{installation.runs.map(run => <li key={run.id}>
        <div className="adm-timeline-head"><strong>Intento {run.attempt} · {run.operationMode === 'CREATE_NEW' ? 'Crear recursos' : 'Adoptar recursos'}</strong><Badge tone={statusTone(run.status)}>{statusLabel(run.status)}</Badge></div>
        <p>{new Date(run.createdAt).toLocaleString('es-ES')}{run.errorCode ? ` · ${run.errorCode}` : ''}</p>
      </li>)}</ul> : <p className="adm-inline-note">Todavía no se ha iniciado el aprovisionamiento.</p>}
    </section>
  </>;
}
