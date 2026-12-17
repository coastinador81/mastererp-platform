import { Image } from 'react-native';

/** Solid angled arrow from the Salas prototype, independent of icon fonts. */
export function SalasCategoryArrow({ direction, color, size = 24 }: { direction: 'left' | 'right'; color: string; size?: number }) {
  const points = direction === 'left' ? '17,1 3,13 17,23 14,13' : '7,1 21,13 7,23 10,13';
  const uri = `data:image/svg+xml,${encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><polygon points="${points}" fill="${color}" stroke="${color}" stroke-width="0.5" stroke-linejoin="round"/></svg>`)}`;
  return <Image source={{ uri }} style={{ width: size, height: size }} accessibilityElementsHidden importantForAccessibility="no" />;
}
