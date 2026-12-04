import '../../../../shared/module-launcher/module-launcher.mjs';

const views = {
  devices: {
    title: 'Dispositivos y sistemas',
    description: 'Administra equipos de red, servidores, seguridad y monitoreo.',
    action: 'Añadir dispositivo',
    noteTitle: 'El inventario aún no está conectado',
    note: 'Cuando exista un contrato backend para Argos, aquí aparecerán los equipos autorizados de tu empresa.',
    columns: ['Nombre', 'Categoría', 'Ubicación', 'Conexión', 'Última actualización'],
    categories: [
      ['Redes', 'Switches · Routers · Puntos de acceso'],
      ['Servidores', 'Físicos · Nube · Máquinas virtuales · Linux · Windows'],
      ['Control de acceso', 'Sistemas y lectores'],
      ['Seguridad', 'Firewalls · Antivirus'],
      ['Monitoreo', 'Zabbix · Grafana · Custom'],
    ],
  },
  locations: {
    title: 'Sedes y zonas',
    description: 'Organiza sedes, pisos y zonas con sus ubicaciones relacionadas.',
    action: 'Crear ubicación',
    noteTitle: 'Todavía no hay ubicaciones conectadas',
    note: 'La jerarquía de sedes, pisos y zonas se mostrará cuando esté definido el contrato de datos.',
    columns: ['Ubicación', 'Tipo', 'Pertenece a', 'Equipos'],
  },
  discovery: {
    title: 'Detección automática',
    description: 'Revisa y clasifica los equipos detectados antes de incorporarlos.',
    action: 'Iniciar descubrimiento',
    noteTitle: 'No hay trabajos de descubrimiento',
    note: 'La ejecución de trabajos y la revisión de candidatos requieren una integración backend vigente.',
    columns: ['Candidato', 'Dirección', 'Tipo sugerido', 'Detectado', 'Revisión'],
  },
  connections: {
    title: 'Conexiones',
    description: 'Consulta el estado de conexión de cada equipo o sistema.',
    action: 'Añadir conexión',
    noteTitle: 'Las conexiones están pendientes',
    note: 'Los controles para configurar conexiones aparecerán cuando exista un contrato autorizado para esa operación.',
    columns: ['Equipo o sistema', 'Tipo de conexión', 'Estado', 'Última comprobación'],
    safety: 'Argos no muestra campos de credenciales sin un flujo seguro aprobado. Las credenciales nunca se guardarán en el frontend, en el almacenamiento local ni en logs.',
  },
  topology: {
    title: 'Topología',
    description: 'Explora las relaciones entre los equipos y sus ubicaciones.',
    action: null,
    noteTitle: 'La topología aparecerá con datos conectados',
    note: 'No hay relaciones de infraestructura disponibles para representar todavía.',
    columns: [],
  },
  history: {
    title: 'Historial',
    description: 'Consulta configuraciones actuales y registros históricos con su fecha de origen.',
    action: 'Consultar historial',
    noteTitle: 'No hay configuraciones registradas',
    note: 'La configuración más reciente se distinguirá del historial cuando el servicio de lectura esté disponible.',
    columns: ['Equipo', 'Tipo de dato', 'Origen', 'Obtenido el', 'Vigencia'],
  },
};

const emptyState = (view) => {
  const table = view.columns.length
    ? `<div class="table-scroll"><table><thead><tr>${view.columns.map((column) => `<th>${column}</th>`).join('')}</tr></thead></table></div>`
    : '';
  const categories = view.categories
    ? `<div class="category-grid">${view.categories.map(([name, detail]) => `<article class="category-card"><span class="category-mark">${name.slice(0, 1)}</span><div><strong>${name}</strong><p>${detail}</p></div><span class="category-pending">Pendiente</span></article>`).join('')}</div>`
    : '';
  const safety = view.safety ? `<p class="security-note"><span aria-hidden="true">◇</span>${view.safety}</p>` : '';
  return `${table}<div class="empty-state"><div class="empty-illustration" aria-hidden="true"><span></span><span></span><span></span><i></i></div><h3>${view.noteTitle}</h3><p>${view.note}</p>${view.action ? `<button class="secondary-button" type="button" disabled>${view.action}<span class="lock-mark" aria-hidden="true">⌑</span></button>` : ''}</div>${categories}${safety}`;
};

function render(viewId) {
  const view = views[viewId] || views.devices;
  const panel = document.querySelector('#view-panel');
  panel.innerHTML = `<div class="panel-heading"><div><div class="panel-kicker">ARGOS <span>/</span> DEV</div><h2>${view.title}</h2><p>${view.description}</p></div>${view.action ? '<span class="contract-tag">API pendiente</span>' : ''}</div>${emptyState(view)}`;
  document.querySelectorAll('[data-view]').forEach((item) => {
    const active = item.dataset.view === viewId;
    if (item.matches('a[data-view]')) {
      if (active) item.setAttribute('aria-current', 'page');
      else item.removeAttribute('aria-current');
    }
  });
  const heading = document.querySelector('h1');
  heading.dataset.section = view.title;
}

const navigation = document.querySelector('#argos-navigation');
const menuToggle = document.querySelector('.menu-toggle');
const menuScrim = document.querySelector('.finance-nav-scrim');

function setMenuOpen(open, restoreFocus = false) {
  navigation.classList.toggle('is-open', open);
  menuToggle.setAttribute('aria-expanded', String(open));
  menuToggle.setAttribute('aria-label', open ? 'Cerrar menú' : 'Abrir menú');
  menuScrim.hidden = !open;
  if (restoreFocus) menuToggle.focus();
}

menuToggle.addEventListener('click', () => {
  setMenuOpen(!navigation.classList.contains('is-open'));
});
menuScrim.addEventListener('click', () => setMenuOpen(false, true));
document.addEventListener('keydown', (event) => {
  if (event.key === 'Escape' && navigation.classList.contains('is-open')) {
    setMenuOpen(false, true);
  }
});
matchMedia('(min-width: 801px)').addEventListener('change', () => setMenuOpen(false));

document.querySelectorAll('[data-view]').forEach((item) => {
  item.addEventListener('click', (event) => {
    if (item.matches('a')) event.preventDefault();
    render(item.dataset.view);
    setMenuOpen(false);
  });
});

render('devices');
