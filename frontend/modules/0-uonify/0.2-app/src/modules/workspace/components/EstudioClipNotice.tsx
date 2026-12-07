import type { ReactNode } from 'react';
import { Icon } from '@/shared/ui';
import '../styles/conversation-estudio-cards.css';

/** Estado del clip que ya no ofrece «Crear» (sin vídeo, no creado, sin confirmar, no se pudo comprobar). Misma
 *  composición y clases que las tarjetas honestas de EstudioClipFlow (rótulo, título, una frase y sus acciones), sin
 *  estilos nuevos. `alert`: un fallo al comprobar o al crear, con la línea de error (icono «x») de su tarjeta de error. */
export function EstudioClipNotice({ eyebrow, title, text, alert = false, children }: {
  eyebrow: string; title?: string; text: string; alert?: boolean; children?: ReactNode;
}) {
  return (
    <section className="estudio-card" aria-label={title ? `${eyebrow}: ${title}` : eyebrow} role={alert ? 'alert' : 'status'}>
      <p className="estudio-eyebrow">{eyebrow}</p>
      {title ? <h3 className="estudio-title">{title}</h3> : null}
      {alert ? <p className="estudio-cost"><Icon name="x" size={15} /> {text}</p> : <p className="estudio-meta">{text}</p>}
      {children ? <div className="estudio-actions">{children}</div> : null}
    </section>
  );
}
