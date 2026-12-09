export const PRODUCT_FOOTER_HEIGHT = 76;
export const PRODUCT_SHEET_PADDING = 10;
const PRODUCT_SHEET_DROP = 10;

function productSheetWidth(width: number) {
  return Math.min(360, Math.max(260, Math.min(width - 40, width * 0.76)));
}

export function productPanelSize(width: number, height: number, insets: { top: number; right: number; bottom: number; left: number }) {
  const safeWidth = Math.max(0, width - insets.left - insets.right);
  const safeHeight = Math.max(0, height - insets.top - insets.bottom - 2 * PRODUCT_SHEET_PADDING);
  const maxHeightAboveFooter = Math.max(0, safeHeight - 2 * (PRODUCT_FOOTER_HEIGHT + PRODUCT_SHEET_DROP));
  const panelHeight = Math.min(safeHeight * 0.94, maxHeightAboveFooter);

  return {
    width: Math.min(productSheetWidth(width) + 10, Math.max(0, safeWidth - 2 * PRODUCT_SHEET_PADDING)),
    height: panelHeight,
    translateY: PRODUCT_SHEET_DROP,
  };
}
