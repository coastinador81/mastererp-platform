import { useCallback, useEffect, useState } from 'react';
import type { EstudioClipClient } from '../api/estudioClip';
import { getPieceVariants } from '../api/estudioVariants';
import { focusComposer } from '../hooks/actions';
import type { ChatClipPhase } from '../model/chatClip';
import type { EstudioCard } from '../model/estudioCard';
import { ConversationClipCard } from './ConversationClipCard';

function formatEur(value: string): string {
  return value.replace('.', ',');
}

/**
 * La tarjeta «Para crear» con sus versiones (x2–x4, boceto v3 de Estudio). Cada versión es una pieza propia, con su
 * cotización y su precio; «Crear las N» es el clic del cliente y autoriza cada una (client_explicit, una por
 * cotización), igual que «Crear» en una sola. Sin versiones es la tarjeta de siempre.
 */
export function ConversationClipVersions({ card, quoteId, active, last, client }: { card: EstudioCard; quoteId: string; active: boolean; last: boolean; client?: EstudioClipClient }) {
  const [variants, setVariants] = useState<string[]>([]);
  const [phases, setPhases] = useState<Record<string, ChatClipPhase>>({});
  const [tick, setTick] = useState(0);

  useEffect(() => {
    const ctrl = new AbortController();
    getPieceVariants(quoteId, ctrl.signal).then(setVariants).catch(() => undefined);
    return () => ctrl.abort();
  }, [quoteId]);

  const onPhase = useCallback((id: string, phase: ChatClipPhase) => {
    setPhases(current => (current[id] === phase ? current : { ...current, [id]: phase }));
  }, []);

  if (!variants.length) return <ConversationClipCard card={card} quoteId={quoteId} active={active} last={last} client={client} />;

  const quotes = [quoteId, ...variants];
  const total = quotes.length;
  const waiting = quotes.filter(id => phases[id] === 'plan').length;
  const priced = typeof card.maxEur === 'string';
  // Mientras alguna versión aún se comprueba, «Crear las N» espera: así cuenta solo las que siguen por crear.
  const checking = quotes.some(id => phases[id] === undefined || phases[id] === 'checking');
  const canCreate = priced && !checking && tick === 0;

  return (
    <div className="estudio-versions" aria-label={`${total} versiones de ${card.title}`}>
      {quotes.map((id, index) => (
        <div key={id} className="estudio-version">
          <p className="estudio-version-label">Versión {index + 1} de {total}</p>
          <ConversationClipCard card={card} quoteId={id} active={active} last={last} client={client}
            group={{ createTick: tick, onPhase }} />
        </div>
      ))}
      {active && waiting > 0 ? (
        <div className="estudio-actions estudio-versions-actions">
          <p className="estudio-versions-cost">
            {priced ? <><strong>Como máximo ≈ {formatEur(((Math.round(Number(card.maxEur) * 100) * waiting) / 100).toFixed(2))} € las {waiting}</strong> · lo paga tu proyecto de Google</> : null}
          </p>
          <button type="button" className="estudio-primary" disabled={!canCreate} onClick={() => setTick(t => t + 1)}>
            {waiting === 1 ? 'Crear' : `Crear las ${waiting}`}
          </button>
          <button type="button" className="estudio-secondary" onClick={focusComposer}>Cambiar</button>
        </div>
      ) : null}
    </div>
  );
}
