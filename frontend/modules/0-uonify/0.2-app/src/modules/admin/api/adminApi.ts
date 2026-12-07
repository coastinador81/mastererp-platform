import { api } from '@/shared/api/client';
import type {
  AdjustmentCategory,
  AdjustmentResult,
  AssistedCustomerInput,
  AssistedCustomerIntake,
  CustomerAssessmentInput,
  AdminInvoice,
  AdminMetrics,
  AdminSession,
  AiProvider,
  AuditEntry,
  AuditEventInput,
  CreditNote,
  CustomerDetail,
  CustomerSummary,
  EmailChallenge,
  InternalNote,
  InstallationEvaluation,
  MetricsRange,
  MfaChallenge,
  MfaMethod,
  ProviderId,
  ProviderPatch,
  SuspendReason,
  Withdrawal,
} from '../model/types';
import type { AssessmentInput, CapacityAssessment, CustomerControlPlane } from '../model/controlPlane';

/**
 * API de administración (/api/admin/*), la única que simula este módulo. Contrato
 * completo en README.md. La sesión del panel es una cookie propia, separada de la de
 * los clientes; todas las rutas salvo /admin/auth/* responden 401 sin ella.
 */

// ── Acceso del equipo ───────────────────────────────────────────────────────

export const adminAuthApi = {
  session: () => api.get<AdminSession>('/admin/auth/session'),
  /** Acceso simple local/desarrollo (correo + contraseña); el 2FA vuelve en producción. */
  password: (email: string, password: string) => api.post<AdminSession>('/admin/auth/password', { email, password }),
  startEmail: (email: string) => api.post<EmailChallenge>('/admin/auth/email/start', { email }),
  resendEmail: (challengeId: string) => api.post<EmailChallenge>('/admin/auth/email/resend', { challengeId }),
  verifyEmail: (challengeId: string, code: string) => api.post<MfaChallenge>('/admin/auth/email/verify', { challengeId, code }),
  verifyMfa: (mfaChallengeId: string, method: MfaMethod, code: string) =>
    api.post<AdminSession>('/admin/auth/mfa/verify', { mfaChallengeId, method, code }),
  logout: () => api.post<{ ok: true }>('/admin/auth/logout'),
};

// ── Resumen ─────────────────────────────────────────────────────────────────

export const fetchMetrics = (range: MetricsRange) => api.get<AdminMetrics>('/admin/metrics', { params: { range } });

// ── Clientes ────────────────────────────────────────────────────────────────

export const customersApi = {
  search: (q: string, status?: string) =>
    api.get<{ customers: CustomerSummary[] }>('/admin/customers', { params: { q: q || undefined, status: status || undefined } }).then(r => r.customers),
  get: (id: string) => api.get<{ customer: CustomerDetail }>(`/admin/customers/${encodeURIComponent(id)}`).then(r => r.customer),
  suspend: (id: string, category: SuspendReason, reason: string) =>
    api.post<{ customer: CustomerDetail }>(`/admin/customers/${encodeURIComponent(id)}/suspend`, { category, reason }).then(r => r.customer),
  reactivate: (id: string, reason: string) =>
    api.post<{ customer: CustomerDetail }>(`/admin/customers/${encodeURIComponent(id)}/reactivate`, { reason }).then(r => r.customer),
  setAiBlocked: (id: string, blocked: boolean, reason: string) =>
    api.post<{ customer: CustomerDetail }>(`/admin/customers/${encodeURIComponent(id)}/ai-block`, { blocked, reason }).then(r => r.customer),
  adjustBalance: (id: string, input: { tokens: number; category: AdjustmentCategory; reason: string }) =>
    api.post<AdjustmentResult>(`/admin/customers/${encodeURIComponent(id)}/balance-adjustments`, input),
  approveAdjustment: (id: string, entryId: string) =>
    api.post<AdjustmentResult>(`/admin/customers/${encodeURIComponent(id)}/balance-adjustments/${encodeURIComponent(entryId)}/approve`),
  addNote: (id: string, text: string) =>
    api.post<{ note: InternalNote }>(`/admin/customers/${encodeURIComponent(id)}/notes`, { text }).then(r => r.note),
  createAssisted: (input: AssistedCustomerInput) =>
    api.post<{ intake: AssistedCustomerIntake }>('/admin/customers/assisted', input).then(r => r.intake),
  evaluateAssisted: (modules: string[], assessment: CustomerAssessmentInput) =>
    api.post<{ evaluation: InstallationEvaluation }>('/admin/customers/assisted/evaluation', { modules, assessment }).then(r => r.evaluation),
  assisted: () =>
    api.get<{ intakes: AssistedCustomerIntake[] }>('/admin/customers/assisted').then(r => r.intakes),
  updateAssistedModules: (id: string, modules: string[]) =>
    api.patch<{ intake: AssistedCustomerIntake }>(`/admin/customers/assisted/${encodeURIComponent(id)}/modules`, { modules }).then(r => r.intake),
  retryAssisted: (id: string, storefrontDomain: string | null) =>
    api.post<{ intake: AssistedCustomerIntake }>(`/admin/customers/assisted/${encodeURIComponent(id)}/retry`, { storefrontDomain }).then(r => r.intake),
  updateOwnerAccess: (id: string, email: string) =>
    api.put<{ intake: AssistedCustomerIntake }>(`/admin/customers/assisted/${encodeURIComponent(id)}/owner-access`, { email }).then(r => r.intake),
  verifyStorefrontDomain: (id: string) =>
    api.post<{ intake: AssistedCustomerIntake }>(`/admin/customers/assisted/${encodeURIComponent(id)}/storefront-domain/verify`).then(r => r.intake),
};

// ── Productos MasterERP e instalaciones ────────────────────────────────────

export const customerControlApi = {
  get: (customerId: string) =>
    api.get<CustomerControlPlane>(`/admin/customers/${encodeURIComponent(customerId)}/control-plane`),
  assess: (customerId: string, input: AssessmentInput) =>
    api.post<{ assessment: CapacityAssessment }>(
      `/admin/customers/${encodeURIComponent(customerId)}/control-plane/assessments`,
      input,
    ),
  decideAssessment: (customerId: string, assessmentId: string, input: { decision: 'APPROVED' | 'REJECTED'; reason: string; version: number }) =>
    api.post<{ assessment: CapacityAssessment }>(
      `/admin/customers/${encodeURIComponent(customerId)}/control-plane/assessments/${encodeURIComponent(assessmentId)}/decision`,
      input,
    ),
  decidePlan: (customerId: string, planId: string, input: { decision: 'APPROVED' | 'REJECTED'; reason: string; version: number }) =>
    api.post<{ ok: true }>(
      `/admin/customers/${encodeURIComponent(customerId)}/control-plane/plans/${encodeURIComponent(planId)}/decision`,
      input,
    ),
};

// ── Proveedores de IA ───────────────────────────────────────────────────────

export const providersApi = {
  list: () => api.get<{ providers: AiProvider[] }>('/admin/providers').then(r => r.providers),
  update: (id: ProviderId, patch: ProviderPatch) =>
    api.patch<{ provider: AiProvider }>(`/admin/providers/${id}`, patch).then(r => r.provider),
};

// ── Auditoría ───────────────────────────────────────────────────────────────

export const auditApi = {
  list: (filters: { q?: string; action?: string; actor?: string }) =>
    api.get<{ entries: AuditEntry[] }>('/admin/audit', { params: { q: filters.q || undefined, action: filters.action || undefined, actor: filters.actor || undefined } }).then(r => r.entries),
  /**
   * Anota una acción hecha con los endpoints de billing o help (precios, artículos,
   * tickets). El backend real la registra él mismo al recibir la llamada con la
   * sesión del panel; esta llamada solo cubre la simulación.
   */
  record: (event: AuditEventInput) => api.post<{ entry: AuditEntry }>('/admin/audit/events', event).then(r => r.entry),
};

// ── Facturación ─────────────────────────────────────────────────────────────

export const financeApi = {
  invoices: (q: string, status?: string) =>
    api.get<{ invoices: AdminInvoice[] }>('/admin/finance/invoices', { params: { q: q || undefined, status: status || undefined } }).then(r => r.invoices),
  withdrawals: () => api.get<{ withdrawals: Withdrawal[] }>('/admin/finance/withdrawals').then(r => r.withdrawals),
  retryWithdrawal: (id: string, reason: string) =>
    api.post<{ withdrawal: Withdrawal }>(`/admin/finance/withdrawals/${encodeURIComponent(id)}/retry`, { reason }).then(r => r.withdrawal),
  creditNotes: () => api.get<{ creditNotes: CreditNote[] }>('/admin/finance/credit-notes').then(r => r.creditNotes),
};

// ── Soporte: borrador de respuesta con Uony ────────────────────────────────

export const draftReplyWithUony = (input: { ticketId: string; subject: string; lastMessage: string; customerName: string }) =>
  api.post<{ draft: string }>('/admin/support/reply-draft', input).then(r => r.draft);
