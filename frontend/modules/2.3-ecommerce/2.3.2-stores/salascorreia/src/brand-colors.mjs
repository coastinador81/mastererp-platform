const valid = (value) => /^#[0-9a-f]{6}$/i.test(value || '');
const foreground = (hex) => {
  const [red, green, blue] = [1, 3, 5].map(index => {
    const channel = Number.parseInt(hex.slice(index, index + 2), 16) / 255;
    return channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * red + 0.7152 * green + 0.0722 * blue > 0.179 ? '#000000' : '#ffffff';
};
const mix = (source, target, ratio) => {
  const channel = (color, index) => Number.parseInt(color.slice(index, index + 2), 16);
  const value = [1, 3, 5].map(index => Math.round(channel(source, index) * (1 - ratio) + channel(target, index) * ratio));
  return `#${value.map(item => item.toString(16).padStart(2, '0')).join('')}`;
};

/** Salas owns its dynamic palette; no other storefront overrides apply. */
export function resolveBrandColors(configured, defaults, storeName = '') {
  const primary = valid(configured?.primaryColor) ? configured.primaryColor : defaults.primary;
  const secondary = valid(configured?.secondaryColor) ? configured.secondaryColor : defaults.accent;
  return { primary, secondary, onPrimary: foreground(primary), onSecondary: foreground(secondary),
    primaryDark: mix(primary, '#000000', 0.22), primarySoft: mix(primary, '#ffffff', 0.9),
    primaryInk: mix(primary, '#000000', 0.68) };
}
