import { useStore } from './store/StoreProvider';
import { colors } from './theme';
import { storefrontConfig } from './config';

const valid = (value?: string) => /^#[0-9a-f]{6}$/i.test(value || '');
const foreground = (hex: string) => {
  const [red, green, blue] = [1, 3, 5].map(index => {
    const channel = Number.parseInt(hex.slice(index, index + 2), 16) / 255;
    return channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * red + 0.7152 * green + 0.0722 * blue > 0.179 ? '#000000' : '#ffffff';
};
const mix = (source: string, target: string, ratio: number) => {
  const channel = (color: string, index: number) => Number.parseInt(color.slice(index, index + 2), 16);
  const value = [1, 3, 5].map(index => Math.round(channel(source, index) * (1 - ratio) + channel(target, index) * ratio));
  return `#${value.map(item => item.toString(16).padStart(2, '0')).join('')}`;
};

export function useBrand() {
  const { catalog } = useStore();
  const configured = catalog?.store.branding;
  const isUonifyStore = storefrontConfig.domain === 'uonify.com' || storefrontConfig.domain.endsWith('.uonify.com');
  const primary = isUonifyStore ? colors.primary : valid(configured?.primaryColor) ? configured!.primaryColor! : colors.primary;
  const secondary = valid(configured?.secondaryColor) ? configured!.secondaryColor! : colors.accent;
  return {
    primary,
    onPrimary: foreground(primary),
    secondary,
    primaryDark: isUonifyStore ? colors.primaryDark : mix(primary, '#000000', 0.22),
    primarySoft: isUonifyStore ? colors.primarySoft : mix(primary, '#ffffff', 0.9),
    primaryInk: mix(primary, '#000000', 0.68),
  };
}
