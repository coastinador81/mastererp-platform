export type LoyaltyLevelConfig = {
  id: 'vecino' | 'frecuente' | 'preferido';
  name: 'Vecino' | 'Frecuente' | 'Preferido';
  pointsRequired: number | null;
  creditReward: number | null;
};

export type LoyaltyEntry = {
  id: string;
  title: string;
  date: string;
  points: number;
  kind: 'earned' | 'redeemed';
};

export type LoyaltyStatus = {
  currentLevel: LoyaltyLevelConfig | null;
  nextLevel: LoyaltyLevelConfig | null;
  progress: number | null;
  pointsRemaining: number | null;
};

// Editable program parameters. Keep unknown rules and customer values null until
// the authoritative store configuration and loyalty service provide them.
export const loyaltyProgram = {
  balance: null as number | null,
  purchasePointsPerCurrencyUnit: null as number | null,
  onTimePaymentBonusPoints: null as number | null,
  levels: [
    { id: 'vecino', name: 'Vecino', pointsRequired: null, creditReward: null },
    { id: 'frecuente', name: 'Frecuente', pointsRequired: null, creditReward: null },
    { id: 'preferido', name: 'Preferido', pointsRequired: null, creditReward: null },
  ] as LoyaltyLevelConfig[],
  history: [] as LoyaltyEntry[],
};

export function getLoyaltyStatus(balance: number | null, levels: LoyaltyLevelConfig[]): LoyaltyStatus {
  if (balance == null || !Number.isFinite(balance)) {
    return { currentLevel: null, nextLevel: null, progress: null, pointsRemaining: null };
  }

  const configuredLevels = levels
    .filter((level): level is LoyaltyLevelConfig & { pointsRequired: number } => level.pointsRequired != null && Number.isFinite(level.pointsRequired))
    .sort((a, b) => a.pointsRequired - b.pointsRequired);
  if (!configuredLevels.length) return { currentLevel: null, nextLevel: null, progress: null, pointsRemaining: null };

  const currentIndex = configuredLevels.reduce((found, level, index) => balance >= level.pointsRequired ? index : found, -1);
  const currentLevel = currentIndex >= 0 ? configuredLevels[currentIndex] : null;
  const nextLevel = configuredLevels[currentIndex + 1] ?? null;
  if (!nextLevel) return { currentLevel, nextLevel: null, progress: currentLevel ? 1 : null, pointsRemaining: null };

  const segmentStart = currentLevel?.pointsRequired ?? 0;
  const segmentSize = nextLevel.pointsRequired - segmentStart;
  const progress = segmentSize > 0 ? Math.max(0, Math.min(1, (balance - segmentStart) / segmentSize)) : null;
  return {
    currentLevel,
    nextLevel,
    progress,
    pointsRemaining: Math.max(0, nextLevel.pointsRequired - balance),
  };
}
