import type { TermsChecks } from '../state/authUi';

/** Texto de cada casilla de condiciones, con su enlace: el mismo en el alta y al volver a aceptarlas. */
export function TermsLabel({ id }: { id: keyof TermsChecks }) {
  if (id === 'terms') {
    return <>
      Acepto las{' '}
      <a href="/terminos" target="_blank" rel="noopener">
        Condiciones del servicio
      </a>{' '}
      de Uonify.
    </>;
  }
  if (id === 'privacy') {
    return <>
      He leído la{' '}
      <a href="/privacidad" target="_blank" rel="noopener">
        Política de privacidad
      </a>
      .
    </>;
  }
  return <>Acepto la cláusula «Modelos de IA de terceros».</>;
}
