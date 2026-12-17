import { Platform, useWindowDimensions } from 'react-native';
import { storefrontConfig } from './config';
import { isSalasDesktop } from './salas-desktop.mjs';

export function useSalasDesktop() {
  return isSalasDesktop(Platform.OS, useWindowDimensions().width, storefrontConfig.domain);
}
