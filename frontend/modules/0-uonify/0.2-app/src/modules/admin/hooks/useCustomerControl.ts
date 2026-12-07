import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ApiError } from '@/shared/api/client';
import { customerControlApi } from '../api/adminApi';
import type { AssessmentInput } from '../model/controlPlane';
import { ADMIN_KEY, ADMIN_META } from './useAdminSession';

const key = (customerId: string) => [ADMIN_KEY, 'customer-control', customerId] as const;

export function useCustomerControl(customerId: string | undefined) {
  return useQuery({
    queryKey: key(customerId ?? ''),
    queryFn: () => customerControlApi.get(customerId ?? ''),
    enabled: !!customerId,
  });
}

export function useCustomerControlActions(customerId: string) {
  const client = useQueryClient();
  const refresh = () => client.invalidateQueries({ queryKey: key(customerId) });
  const assess = useMutation({
    meta: ADMIN_META,
    mutationFn: (input: AssessmentInput) => customerControlApi.assess(customerId, input),
    onSuccess: refresh,
  });
  const decideAssessment = useMutation({
    meta: ADMIN_META,
    mutationFn: ({ assessmentId, ...input }: { assessmentId: string; decision: 'APPROVED' | 'REJECTED'; reason: string; version: number }) =>
      customerControlApi.decideAssessment(customerId, assessmentId, input),
    onSuccess: refresh,
  });
  const decidePlan = useMutation({
    meta: ADMIN_META,
    mutationFn: ({ planId, ...input }: { planId: string; decision: 'APPROVED' | 'REJECTED'; reason: string; version: number }) =>
      customerControlApi.decidePlan(customerId, planId, input),
    onSuccess: refresh,
    // Un 409 (versión obsoleta, plan reemplazado o ya decidido) recarga el plano de control con el
    // mismo mecanismo que onSuccess, para que la vista refleje el estado real. Sin UX nueva.
    onError: error => { if (error instanceof ApiError && error.status === 409) refresh(); },
  });
  return { assess, decideAssessment, decidePlan };
}
