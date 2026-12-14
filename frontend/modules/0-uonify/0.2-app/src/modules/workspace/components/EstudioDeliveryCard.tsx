import { Icon } from '@/shared/ui';
import '../styles/conversation-estudio-cards.css';

// Literal aprobado por el dueño (29-10-2026) para la entrega en curso o pendiente.
/** Entrega fallida (11-12-2026): la pieza se creó, pero no se pudo copiar a su Google Cloud. Honesto: no promete que
 *  se esté guardando. NUNCA «sin coste» (se generó y se cobró). */
export const DELIVERY_FAILED_TEXT = 'Tu pieza se creó, pero no pudimos guardarla en tu Google Cloud. Pulsa «Comprobar de nuevo»; si sigue igual, pídesela a Uony otra vez.';
export const DELIVERY_FAILED_LABEL = 'No se pudo guardar';
const DELIVERY_TEXT = 'Tu pieza está hecha. Estamos terminando de guardarla en tu Google Cloud; no tienes que hacer nada. Vuelve a comprobarlo en un momento.';

/** Tarjeta HONESTA de entrega al Drive de un vídeo YA creado y COBRADO (salió de EstudioClipFlow para reutilizarla en
 *  la tarjeta del chat). `eyebrow` distingue la fase: «Guardándose en tu Google Cloud» (11-12: la pieza se guarda en su nube, no en Drive) (entrega perezosa en curso) o
 *  «Guardado pendiente» (entrega fallida, reintentable). Título, cuerpo y botones son los literales aprobados por el
 *  dueño (29-10-2026). NUNCA dice «sin coste». «Comprobar de nuevo» no crea ni cobra. `text` sustituye el cuerpo solo
 *  cuando el cliente sí tiene que hacer algo (p. ej., reconectar su Drive): el mensaje card-safe del servidor.
 *  `secondary`: en una tarjeta de vídeo del chat que no es la activa, «Comprobar de nuevo» va como botón secundario
 *  (un solo botón sólido por vista). */
/** 14-12 (dueño): con el permiso de Google caducado, «Comprobar de nuevo» no arregla nada. `onReconnect` pone delante
 *  «Volver a conectar Google», que abre la tarjeta de Google del chat con su «Volver a autorizar Google». */
export function EstudioDeliveryCard({ eyebrow, text, onRecheck, onChangePhoto, onReconnect, secondary = false }: { eyebrow: string; text?: string; onRecheck: () => void; onChangePhoto?: () => void; onReconnect?: () => void; secondary?: boolean }) {
  return (
    <section className="estudio-card" aria-label={text ? 'Tu pieza se creó; falta guardarla en tu Google Cloud' : 'Tu pieza se creó; se está guardando en tu Google Cloud'} role="status">
      <p className="estudio-eyebrow">{eyebrow}</p>
      <h3 className="estudio-title">Tu pieza se creó</h3>
      <p className="estudio-meta">{text ?? DELIVERY_TEXT}</p>
      <div className="estudio-actions">
        {onReconnect ? <button type="button" className={secondary ? 'estudio-secondary' : 'estudio-primary'} onClick={onReconnect}>Volver a conectar Google</button> : null}
        <button type="button" className={secondary || onReconnect ? 'estudio-secondary' : 'estudio-primary'} onClick={onRecheck}><Icon name="refresh-cw" size={14} /> Comprobar de nuevo</button>
        {onChangePhoto ? <button type="button" className="estudio-secondary" onClick={onChangePhoto}><Icon name="image" size={14} /> Empezar otro</button> : null}
      </div>
    </section>
  );
}
