import { Link, useParams } from 'react-router';
import { Alert, Icon } from '@/shared/ui';
import { useCustomer } from '../../hooks/useCustomers';
import { useCustomerControl, useCustomerControlActions } from '../../hooks/useCustomerControl';
import { useAdminMember } from '../../hooks/useAdminSession';
import { can } from '../../model/permissions';
import { PageHeader, QueryState } from '../common/PageParts';
import { AssessmentPanel } from './AssessmentPanel';
import { CommercialModulesPanel } from './CommercialModulesPanel';
import { InstallationOverview } from './InstallationOverview';

export function CustomerControlPage() {
  const { customerId = '' } = useParams();
  const customer = useCustomer(customerId);
  const control = useCustomerControl(customerId);
  const actions = useCustomerControlActions(customerId);
  const member = useAdminMember();
  const canReview = can(member.role, 'customers.provisioningReview');
  const canApprove = can(member.role, 'customers.provisioningApprove');
  const installation = control.data?.installations[0];

  return <div className="adm-page">
    <Link className="adm-back" to={`/admin/clientes/${customerId}`}><Icon name="arrow-left" size={14} />Ficha del cliente</Link>
    <PageHeader title="Productos e instalaciones" description={customer.data ? `${customer.data.company} · Control comercial y técnico de MasterERP` : 'Control comercial y técnico de MasterERP'} />
    <QueryState isPending={control.isPending} error={control.error} onRetry={() => void control.refetch()} loadingLabel="Cargando instalación…">
      {control.data ? <>
        {!control.data.tenantId || !control.data.companyId ? <Alert tone="amber" role="status" title="Vinculación pendiente">La cuenta Uonify aún no está vinculada a un tenant y una empresa MasterERP. No se puede evaluar ni aprovisionar.</Alert> : null}
        <CommercialModulesPanel modules={control.data.modules} />
        {installation && control.data.companyId ? <>
          <AssessmentPanel assessment={installation.assessment} companyId={control.data.companyId} installationId={installation.id} canReview={canReview} pending={actions.assess.isPending} error={actions.assess.error} onSubmit={input => actions.assess.mutate(input)} />
          <InstallationOverview installation={installation} canApprove={canApprove} pending={actions.decidePlan.isPending} onPlanDecision={input => actions.decidePlan.mutate(input)} />
        </> : <Alert tone="info" role="status" title="Sin instalación">Esta cuenta aún no tiene una instalación MasterERP asociada.</Alert>}
      </> : null}
    </QueryState>
  </div>;
}
