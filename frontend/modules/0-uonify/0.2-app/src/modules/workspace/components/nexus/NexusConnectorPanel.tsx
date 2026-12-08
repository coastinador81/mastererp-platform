import { useState } from 'react';
import { ShieldCheck, Sparkles } from 'lucide-react';
import type { NexusConnectorDetails } from '../../../../../../0.3-nexus/src/model/nexusCatalog';
import '../../styles/nexus-connector.css';

interface Props {
  name: string;
  details: NexusConnectorDetails;
}

/** Ficha de un conector que todavía no se puede conectar: lo explica al pulsar «Conectar» y no guarda nada. */
export function NexusConnectorPanel({ name, details }: Props) {
  const [explained, setExplained] = useState(false);
  return <div className="nxr-panel">
    <p className="nxr-lead">{details.does}</p>
    <section aria-labelledby="nxr-uony">
      <h3 id="nxr-uony"><Sparkles size={15} aria-hidden="true" /> Qué podrá hacer Uony</h3>
      <ul>{details.uony.map(item => <li key={item}>{item}</li>)}</ul>
    </section>
    <section aria-labelledby="nxr-permissions">
      <h3 id="nxr-permissions"><ShieldCheck size={15} aria-hidden="true" /> Permisos que se solicitarán</h3>
      <ul>{details.permissions.map(item => <li key={item}>{item}</li>)}</ul>
    </section>
    <div className="nxr-actions"><button className="nxs-primary" onClick={() => setExplained(true)} aria-label={`Conectar ${name}`}>Conectar</button><span>Tú decides qué permisos concedes al conectarla.</span></div>
    {explained && <p className="nxr-note" role="status">{name} todavía no se puede conectar desde tu cuenta. Falta que Uonify termine de prepararlo; no tienes que hacer nada. Vuelve a intentarlo más adelante.</p>}
  </div>;
}
