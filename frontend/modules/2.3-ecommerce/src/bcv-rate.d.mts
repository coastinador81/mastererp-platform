export function formatBcvRate(rate: number | string): string;
export function isVenezuelanCompany(company?: {country_code?: string; base_currency_code?: string}): boolean;
export function millisecondsUntilNextBcvRefresh(now?: Date): number;
