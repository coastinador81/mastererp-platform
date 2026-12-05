interface Props { name: string; canManage: boolean }

/** Abre el flujo NEXUS existente; la sesión y la elegibilidad se verifican en destino. */
export function PaymentProviderEntry({name, canManage}: Props) {
  return <section className="nexus-provider-setup">
    <h3>Conectar {name}</h3>
    <p>La cuenta pertenece a tu empresa. NEXUS comprueba el país legal, los permisos y la capacidad de cobro. Después eliges en qué tiendas habilitarla.</p>
    {canManage ? <a className="nexus-primary" href="https://nexus-dev.uonify.com/#/payments">Gestionar {name} en NEXUS</a>
      : <p role="status">Tu rol no permite administrar conexiones de pago.</p>}
    <p>Comprueba el espacio y la empresa seleccionados al abrir NEXUS. La moneda se valida para cada cobro.</p>
  </section>;
}
