import { useState } from 'react';
import { STRIPE_SETUP_OPTIONS, type PaymentProviderSetupMode } from '../../../../../../0.3-nexus/src/model/nexusCatalog';

interface Props {
  canManage: boolean;
  onStart?: (mode: PaymentProviderSetupMode) => void;
  busy?: boolean;
}

/** Adaptador visual de Uonify; opciones y semántica provienen del catálogo canónico de NEXUS. */
export function PaymentProviderSetup({ canManage, onStart, busy = false }: Props) {
  const [mode, setMode] = useState<PaymentProviderSetupMode | null>(null);
  if (!canManage) return <p className="nexus-dialog-note">Puedes consultar este proveedor, pero tu rol no permite conectar cuentas de pago.</p>;
  return <section className="nexus-provider-setup" aria-labelledby="nexus-provider-setup-title">
    <h3 id="nexus-provider-setup-title">¿Cómo quieres empezar?</h3>
    <p>La cuenta pertenece a tu empresa. NEXUS solo conservará una referencia segura y el estado de la autorización.</p>
    <div className="nexus-setup-options" role="radiogroup" aria-label="Tipo de cuenta Stripe">
      {STRIPE_SETUP_OPTIONS.map(option => <button key={option.id} type="button" role="radio" aria-checked={mode === option.id}
        className={mode === option.id ? 'is-selected' : ''} onClick={() => setMode(option.id)}>
        <strong>{option.title}</strong><span>{option.description}</span>
      </button>)}
    </div>
    <button type="button" className="nexus-primary" disabled={!mode || busy || !onStart}
      onClick={() => mode && onStart?.(mode)}>{busy ? 'Preparando Stripe…' : 'Continuar con Stripe'}</button>
    {!onStart && <p className="nexus-dialog-note" role="status">La selección ya está definida. La conexión se habilitará cuando la API segura de NEXUS esté desplegada.</p>}
  </section>;
}
