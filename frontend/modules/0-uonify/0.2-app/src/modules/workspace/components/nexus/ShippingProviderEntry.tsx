import { useMastererp } from '@/modules/erp';
import type { NexusConnector } from '../../../../../../0.3-nexus/src/model/nexusCatalog';

/** Provider registration is not an operational carrier integration. */
export function ShippingProviderEntry({ connector }: { connector: NexusConnector }) {
  const context = useMastererp(state => state.context);
  const canReadDelivery = context?.modules?.includes('digital_sales.ecommerce')
    && context.permissions.includes('digital_sales.ecommerce.read');
  return <section className="nxr-panel">
    <p className="nxr-lead">{connector.does}</p>
    <p role="status">La conexión automática con {connector.name} todavía no está disponible. No se crearán etiquetas ni se consultarán tarifas del transportista.</p>
    {canReadDelivery && <p>La recogida en tienda y las modalidades de entrega actuales se gestionan en <a href="/espacio/ecommerce/entrega-por-tienda">Entrega por tienda</a>, dentro de Uonify.</p>}
  </section>;
}
