export const MOBILE_PANEL_BREAKPOINT = 600;
export const ASSISTANT_BOTTOM_OFFSET = 76;
export const PRODUCT_SHEET_PADDING = 10;
const PRODUCT_SHEET_DROP = 10;

export function productSheetWidth(width: number) {
  return Math.min(360, Math.max(260, Math.min(width - 40, width * 0.76)));
}

export function mobilePanelSize(width: number, height: number, insets: { top: number; right: number; bottom: number; left: number }) {
  const safeWidth = Math.max(0, width - insets.left - insets.right);
  const originalHeight = Math.max(0, height - insets.top - insets.bottom - 2 * PRODUCT_SHEET_PADDING) * 0.94;
  const assistantSpace = height - insets.top - ASSISTANT_BOTTOM_OFFSET;
  const panelHeight = Math.max(0, Math.min(originalHeight, assistantSpace));

  return {
    width: Math.min(productSheetWidth(width) + 10, Math.max(0, safeWidth - 2 * PRODUCT_SHEET_PADDING)),
    height: panelHeight,
    productTranslateY: PRODUCT_SHEET_DROP - (originalHeight - panelHeight) / 2,
  };
}
