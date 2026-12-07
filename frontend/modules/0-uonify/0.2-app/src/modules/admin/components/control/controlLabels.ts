import type { BadgeTone } from '@/shared/ui';
import type { ControlStatus, DeploymentProfile } from '../../model/controlPlane';

export const PROFILE_LABELS: Record<DeploymentProfile, string> = {
  STANDARD_SERVERLESS: 'Standard Serverless',
  SCALE_RELATIONAL: 'Scale Relational',
};

const STATUS_LABELS: Record<string, string> = {
  DRAFT: 'Borrador', CONNECTIONS_PENDING: 'Conexión pendiente', PLANNING: 'En planificación',
  AWAITING_APPROVAL: 'Pendiente de aprobación', PROVISIONING: 'Aprovisionando',
  VALIDATING: 'Validando', ACTIVE: 'Activo', ACTION_REQUIRED: 'Requiere atención',
  FAILED_RECOVERABLE: 'Fallo recuperable', REVIEW_REQUIRED: 'Revisión necesaria',
  APPROVED: 'Aprobado', REJECTED: 'Rechazado', CONTRACTED: 'Contratado',
  ENTITLED: 'Habilitado', SUSPENDED: 'Suspendido', CONNECTED: 'Conectada',
  DISCONNECTED: 'Desconectada', QUEUED: 'En cola', RUNNING: 'En curso',
  SUCCEEDED: 'Completado', FAILED: 'Fallido', SUPERSEDED: 'Sustituido', ROLLED_BACK: 'Revertido',
};

export function statusLabel(status: string): string {
  return STATUS_LABELS[status] ?? status.toLowerCase().replaceAll('_', ' ');
}

export function statusTone(status: string): BadgeTone {
  if (['ACTIVE', 'APPROVED', 'CONNECTED', 'SUCCEEDED', 'ENTITLED'].includes(status)) return 'green';
  if (['FAILED', 'FAILED_RECOVERABLE', 'REJECTED', 'ACTION_REQUIRED', 'DISCONNECTED'].includes(status)) return 'red';
  if (['AWAITING_APPROVAL', 'REVIEW_REQUIRED', 'CONNECTIONS_PENDING', 'QUEUED'].includes(status)) return 'amber';
  return 'neutral';
}

export function controlStep(status: ControlStatus): number {
  const order: ControlStatus[] = ['DRAFT', 'CONNECTIONS_PENDING', 'PLANNING', 'AWAITING_APPROVAL', 'PROVISIONING', 'VALIDATING', 'ACTIVE'];
  return Math.max(0, order.indexOf(status));
}
