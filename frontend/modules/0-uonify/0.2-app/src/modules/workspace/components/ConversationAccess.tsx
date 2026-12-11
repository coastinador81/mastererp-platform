import type { ReactNode } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useNavigate } from 'react-router';
import { useSession } from '@/modules/auth';
import { billingApi } from '@/modules/billing';
import { USE_MOCKS } from '@/shared/api/config';
import { Alert, Button, Spinner } from '@/shared/ui';

export function ConversationAccess({ children }: { children: ReactNode }) {
  if (USE_MOCKS) return children;
  return <LiveConversationAccess>{children}</LiveConversationAccess>;
}

function LiveConversationAccess({ children }: { children: ReactNode }) {
  const { status, user } = useSession();
  const navigate = useNavigate();
  const access = useQuery({ queryKey: ['workspace-access', user?.email],
    queryFn: () => billingApi.workspaceAccess(), enabled: !USE_MOCKS && status === 'ready',
    retry: false, refetchOnWindowFocus: false });
  if (status === 'loading') return <Spinner label="Comprobando acceso a Uony…" />;
  if (status === 'ready' && access.isPending) return <Spinner label="Comprobando acceso a Uony…" />;
  if (status === 'ready' && access.data?.status === 'allowed') return children;
  return <div className="conversation-connection-request">
    <Alert title={access.isError ? 'No se pudo comprobar el acceso a Uony' : 'Prepara Uony para utilizar el chat'}>
      Puedes seguir trabajando en tus aplicaciones. La configuración de IA se completa por separado.
    </Alert>
    {access.isError ? <Button onClick={() => void access.refetch()}>Reintentar</Button> : null}
    <Button onClick={() => navigate('/espacio')}>Configurar Uony</Button>
  </div>;
}
