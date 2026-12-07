import { useStore } from './store/StoreProvider';
import { colors } from './theme';

const valid = (value?: string) => /^#[0-9a-f]{6}$/i.test(value || '');
const mix = (source: string, target: string, ratio: number) => {
  const channel = (color: string, index: number) => Number.parseInt(color.slice(index, index + 2), 16);
  const value = [1, 3, 5].map(index => Math.round(channel(source, index) * (1 - ratio) + channel(target, index) * ratio));
  return `#${value.map(item => item.toString(16).padStart(2, '0')).join('')}`;
};

export function useBrand() {
  const { catalog } = useStore();
  const configured = catalog?.store.branding;
  const tumandaito = (catalog?.store.name || '').toLocaleLowerCase('es').replace(/[^a-z]/g, '').includes('tumandaito');
  const primary = tumandaito ? '#acc70d' : valid(configured?.primaryColor) ? configured!.primaryColor! : colors.primary;
  const secondary = tumandaito ? '#acc70d' : valid(configured?.secondaryColor) ? configured!.secondaryColor! : colors.accent;
  return {
    primary,
    secondary,
    primaryDark: tumandaito ? '#1c7032' : mix(primary, '#000000', 0.22),
    primarySoft: mix(primary, '#ffffff', 0.9),
    primaryInk: tumandaito ? '#1c7032' : mix(primary, '#000000', 0.68),
  };
}
