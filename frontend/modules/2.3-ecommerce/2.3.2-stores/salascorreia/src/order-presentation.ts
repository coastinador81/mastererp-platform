import type Ionicons from '@expo/vector-icons/Ionicons';
import { orderTracking } from './order-tracking.mjs';
import { storeCopy as t } from './storefront-copy';
import { colors } from './theme';

export function orderPresentation(status: string, pickup: boolean, primary: string) {
  const tracking = orderTracking(status, pickup);
  const labels: Record<string, string> = {
    PENDING: t("storefront.e63b22114df6efa2cfe4"),
    CONFIRMED: t("storefront.78aceb46b60364d84bc1"),
    PREPARING: t("storefront.c7be1e506238ba29571b"),
    READY: pickup ? t("storefront.46ecdd599e14d7a0a073") : t("storefront.50750229e17886ad2902"),
    OUT_FOR_DELIVERY: t("storefront.5fd2b90485079a1f2540"),
    DELIVERED: pickup ? t("storefront.1a927d688f3bc20ffd09") : t("storefront.424289ca8830fd323755"),
    CANCELLED: t("storefront.5473d1ed4cb0559cf99a"),
  };
  const descriptions: Record<string, string> = {
    PENDING: t("storefront.33b326821382d23bf898"),
    CONFIRMED: t("storefront.09ebfbac087fecac26f1"),
    PREPARING: t("storefront.abcdfd3f9c0464013f7b"),
    READY: pickup ? t("storefront.a2b26a3d093abe27c66c") : t("storefront.721325bafe78b22d02cd"),
    OUT_FOR_DELIVERY: t("storefront.bf14cf4b7a7277298796"),
    DELIVERED: pickup ? t("storefront.ca563b252f1a84f5b888") : t("storefront.4e1ad6f87bb6ab7f8817"),
    CANCELLED: t("storefront.d7eb420646a7ec1f7b99"),
  };
  const semanticColor = tracking.semantic === 'cancelled' ? colors.danger : tracking.semantic === 'preparing' ? '#956000' : tracking.semantic === 'positive' ? '#246B33' : primary;
  const icon: keyof typeof Ionicons.glyphMap = tracking.semantic === 'cancelled' ? 'close-circle-outline' : tracking.semantic === 'positive' ? (pickup ? 'storefront-outline' : 'checkmark-circle-outline') : tracking.semantic === 'preparing' ? 'time-outline' : 'cube-outline';
  return { tracking, labels, descriptions, color: semanticColor, icon, label: labels[tracking.status] || status };
}
