export async function readProviderEligibility(workspace) {
  const result = await workspace.request(
    `/v1/companies/${encodeURIComponent(workspace.company)}/nexus/payment-providers`,
    {headers: {'x-tenant-id': workspace.tenant}},
  );
  if (result?.schema_version !== 'payment-provider-eligibility-v1'
      || !Array.isArray(result.providers)) throw new Error('NEXUS no devolvió una política válida.');
  return result;
}
