import { useQuery } from '@tanstack/react-query';
import { amazonVendorApi } from '../api/amazonVendorApi';

export const amazonVendorConnectionKey = (account: string) => ['amazon-vendor-connection', account];

export function useAmazonVendorConnection(account: string) {
  return useQuery({ queryKey: amazonVendorConnectionKey(account), queryFn: ({ signal }) => amazonVendorApi.state(signal), enabled: !!account, retry: false, staleTime: 0, gcTime: 0 });
}
