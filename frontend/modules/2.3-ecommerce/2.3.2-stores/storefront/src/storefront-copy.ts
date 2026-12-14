import { storefrontConfig } from './config';

/** The existing Salas preset is Portuguese; other stores retain their current copy. */
export const isPortugueseStore = storefrontConfig.domain === 'salascorreia.pt';
export const storeCopy = (portuguese: string, spanish: string) => isPortugueseStore ? portuguese : spanish;
