export type DeploymentProfile = 'STANDARD_SERVERLESS' | 'SCALE_RELATIONAL';
export type ControlStatus =
  | 'DRAFT'
  | 'CONNECTIONS_PENDING'
  | 'PLANNING'
  | 'AWAITING_APPROVAL'
  | 'PROVISIONING'
  | 'VALIDATING'
  | 'ACTIVE'
  | 'ACTION_REQUIRED'
  | 'FAILED_RECOVERABLE';

export interface CommercialModule {
  code: string;
  name: string;
  version: number;
  status: 'CONTRACTED' | 'ENTITLED' | 'ACTIVE' | 'SUSPENDED';
  required: boolean;
}

export interface CapacityAssessment {
  id: string;
  companyId: string;
  recommendedProfile: DeploymentProfile | null;
  status: 'DRAFT' | 'REVIEW_REQUIRED' | 'APPROVED' | 'REJECTED';
  version: number;
  answers: {
    monthlyOrders: number;
    catalogSkus: number;
    stores: number;
    nodes: number;
    requiresFinance: boolean;
    relationalReporting: boolean;
  };
}

export interface NexusAwsConnection {
  reference: string;
  accountLabel: string;
  region: string;
  status: 'CONNECTED' | 'ACTION_REQUIRED' | 'DISCONNECTED';
  checkedAt: string | null;
}

export interface ActivationReadiness {
  ready: boolean;
  missing_connections: string[];
  missing_repositories: string[];
  missing_evidence: string[];
  deployment_succeeded: boolean;
}

export interface DeploymentPlanSummary {
  id: string;
  version: number;
  profile: DeploymentProfile;
  status: 'AWAITING_APPROVAL' | 'APPROVED' | 'REJECTED' | 'ACTIVE' | 'SUPERSEDED';
  optimisticVersion: number;
  createdAt: string;
}

export interface DeploymentRunSummary {
  id: string;
  planId: string;
  attempt: number;
  operationMode: 'CREATE_NEW' | 'ADOPT_EXISTING';
  status: 'QUEUED' | 'PROVISIONING' | 'VALIDATING' | 'SUCCEEDED' | 'FAILED_RECOVERABLE' | 'ROLLED_BACK' | 'SUPERSEDED';
  createdAt: string;
  finishedAt: string | null;
  errorCode: string | null;
}

export interface CustomerInstallationSummary {
  id: string;
  reference: string;
  environment: 'DEV' | 'STAGING' | 'PRODUCTION';
  region: string;
  status: ControlStatus;
  version: number;
  profile: DeploymentProfile | null;
  assessment: CapacityAssessment | null;
  connection: NexusAwsConnection | null;
  activationReadiness: ActivationReadiness;
  sourceConnections: Array<{ type: 'AWS' | 'GITHUB'; status: string; owner: string | null; region: string | null }>;
  repositories: Array<{ type: string; owner: string; name: string; status: string }>;
  validationEvidence: Array<{ type: string; status: string }>;
  plans: DeploymentPlanSummary[];
  runs: DeploymentRunSummary[];
}

export interface CustomerControlPlane {
  customerId: string;
  tenantId: string | null;
  companyId: string | null;
  modules: CommercialModule[];
  installations: CustomerInstallationSummary[];
}

export type AssessmentInput = CapacityAssessment['answers'] & {
  installationId: string;
  companyId: string;
};
