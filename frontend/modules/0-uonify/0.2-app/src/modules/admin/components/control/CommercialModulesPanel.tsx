import { Badge } from '@/shared/ui';
import type { CommercialModule } from '../../model/controlPlane';
import { statusLabel, statusTone } from './controlLabels';

export function CommercialModulesPanel({ modules }: { modules: CommercialModule[] }) {
  return (
    <section className="adm-panel">
      <div className="adm-panel-head"><div><h2>Productos contratados</h2><p>Derechos comerciales; no significan que el módulo ya esté desplegado.</p></div></div>
      {modules.length ? <ul className="adm-timeline">{modules.map(module => <li key={module.code}>
        <div className="adm-timeline-head"><strong>{module.name}</strong><Badge tone={statusTone(module.status)}>{statusLabel(module.status)}</Badge></div>
        <p>{module.code} · contrato v{module.version}{module.required ? ' · obligatorio' : ''}</p>
      </li>)}</ul> : <p className="adm-inline-note">Todavía no hay módulos MasterERP contratados.</p>}
    </section>
  );
}
