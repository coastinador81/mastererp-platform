/**
 * Catálogo de textos en español de España. Es el idioma por defecto y la FORMA
 * canónica del catálogo: cualquier idioma nuevo (p. ej. `en.ts`) debe tener esta
 * misma estructura (`satisfies Messages`). De momento solo arranca con textos
 * compartidos; la migración del resto de pantallas a `t(...)`/`m` es posterior.
 */
export const esES = {
  common: {
    save: 'Guardar cambios',
    discard: 'Descartar',
    cancel: 'Cancelar',
    retry: 'Reintentar',
    close: 'Cerrar',
    loading: 'Cargando…',
  },
  language: {
    label: 'Idioma',
    pick: 'Elige el idioma de la aplicación',
    comingSoon: 'no disponible',
    current: 'Idioma actual: {name}',
  },
  erp: {
    signIn: 'Inicia sesión para acceder a este espacio.',
    renew: 'Tu acceso necesita renovarse. Vuelve a iniciar sesión.',
    notLinked: 'Tu identidad todavía no tiene acceso asignado en MasterERP.',
    mismatch: 'La identidad no coincide con la cuenta existente. Inicia con correo para conservar tu acceso.',
    noSpace: 'Todavía no tienes un espacio asignado.',
    chooseSpace: 'Selecciona un espacio para continuar.',
    chooseCompany: 'Selecciona una empresa para continuar.',
    noCompany: 'No hay empresas activas autorizadas para este módulo.',
    checking: 'Validando espacio y permisos…',
    sessionChanged: 'Tu sesión de Uonify ha cambiado. Vuelve a entrar.',
    unavailable: 'No se pudo validar el acceso. Vuelve a intentarlo.',
    verificationFailed: 'No se ha podido verificar el acceso. Vuelve a intentarlo.',
    subscription: 'Necesitas una prueba o suscripción vigente para conectar tus herramientas.',
    context: 'Espacio y empresa', space: 'Espacio', company: 'Empresa',
    selectSpace: 'Selecciona un espacio', selectCompany: 'Selecciona una empresa',
    signInAgain: 'Volver a iniciar sesión', revalidate: 'Revalidar acceso',
  },
  ecommerce: {
    summary: 'Resumen', orders: 'Pedidos', preparation: 'Preparación', routes: 'Rutas', nodes: 'Nodos',
    payments: 'Configuración de tienda', delivery: 'Entrega por tienda', translations: 'Traducciones', products: 'Productos',
    categories: 'Categorías', attributes: 'Atributos', brands: 'Marcas', suppliers: 'Proveedores', inventory: 'Inventario',
    administration: 'Administración', operations: 'Operaciones', stores: 'Tiendas', catalog: 'Catálogo',
    liveData: 'Datos reales de Ecommerce',
    loading: 'Cargando operaciones…', loadingStores: 'Cargando tiendas…',
    storesError: 'No pudimos cargar las tiendas de esta empresa.',
    denied: 'Tu cuenta no tiene acceso a esta sección en este espacio.',
    checkMenu: 'Consulta el acceso desde el menú de Ecommerce.',
    chooseCompany: 'Selecciona una empresa en el menú de Ecommerce.',
    pending: 'Pendiente', collapse: 'Replegar menú', pin: 'Fijar menú', expand: 'Expandir y fijar menú',
    menu: 'Menú de Ecommerce', shortcuts: 'Accesos de Ecommerce', openMenu: 'Abrir menú de Ecommerce',
  },
  workspace: {
    applications: 'Mis aplicaciones', intro: 'Trabaja con los módulos de tu espacio. No necesitas configurar la IA para utilizarlos.',
    loading: 'Consultando aplicaciones…', review: 'Revisa el acceso a tus aplicaciones',
    session: 'Comprueba tu sesión y el espacio seleccionado.', refresh: 'Actualizar acceso',
    separate: 'La conversación con Uony se prepara por separado.', prepare: 'Preparar o abrir Uony',
    returnChat: 'Volver al chat', returnChatHint: 'Volver al chat sin perder la conversación',
    openServices: 'Abrir servicios de Uonify', services: 'Servicios de Uonify', region: 'Espacio de trabajo',
  },
  pages: { aplicaciones: 'Mis aplicaciones', configuracion: 'Configuración', facturacion: 'Facturación' },
  services: {
    ecommerce: 'Ecommerce', erp: 'ERP', producto: 'Producto', analitica: 'Analítica', auditoria: 'Captura y auditoría',
    agentes: 'Agentes', academy: 'Academy', logistica: 'Logística', fabrica: 'Fábrica y proveedores', nexus: 'Nexus', estudio: 'Estudio',
  },
} as const;

/** Forma del catálogo; todo idioma debe cumplirla. */
type TextShape<T> = { [K in keyof T]: T[K] extends string ? string : TextShape<T[K]> };
export type Messages = TextShape<typeof esES>;
