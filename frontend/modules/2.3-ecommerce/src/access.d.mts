export const operationsModule: 'erp.operations';
export const routePermissions: Readonly<Record<string, string | null>>;
export function canOpenOperationsRoute(
  context: { modules?: readonly string[]; permissions?: readonly string[] } | null | undefined,
  route: string,
): boolean;
