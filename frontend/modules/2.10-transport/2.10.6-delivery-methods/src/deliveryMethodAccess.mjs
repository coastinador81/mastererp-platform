export const DELIVERY_METHODS_WRITE = 'transport.delivery_methods.write';

export function canManageDeliveryMethods(permissions = []) {
  return Array.isArray(permissions) && permissions.includes(DELIVERY_METHODS_WRITE);
}
