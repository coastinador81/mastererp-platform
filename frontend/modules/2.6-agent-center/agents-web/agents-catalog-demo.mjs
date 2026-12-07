const MODE_LABEL = {
  simple: 'Agente simple',
  orchestrator: 'Coordinador',
};

const PREDEFINED_MODULE_AGENTS = [
  { name: 'Finanzas', mode: 'simple' },
  { name: 'Ecommerce', mode: 'simple' },
  { name: 'Inventario', mode: 'simple' },
  { name: 'CRM', mode: 'orchestrator' },
  { name: 'Marketing', mode: 'simple' },
  { name: 'Servicios', mode: 'simple' },
  { name: 'Transporte', mode: 'simple' },
  { name: 'Productividad', mode: 'orchestrator' },
  { name: 'Punto de venta', mode: 'simple' },
  { name: 'Estudio', mode: 'simple' },
];

const CAPABILITY_LABEL = {
  'mod-crm': 'CRM',
  'mod-ecommerce': 'Ecommerce',
  'mod-finanzas': 'Finanzas',
  'mod-inventario': 'Inventario',
  'mod-marketing': 'Marketing',
  'mod-servicios': 'Servicios',
  'mod-transporte': 'Transporte',
  'mod-productividad': 'Productividad',
  'mod-pos': 'Punto de venta',
  'mod-estudio': 'Estudio',
};

function escapeHtml(s) {
  return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;');
}

function capabilityLabel(id) {
  return CAPABILITY_LABEL[id] || id;
}

function bindAgentRows() {
  document.querySelectorAll('[data-agent]').forEach((row) => {
    const open = () => {
      location.href = `configuracion.html?agente=${encodeURIComponent(row.dataset.agent)}`;
    };
    row.addEventListener('click', (event) => {
      if (!event.target.closest('a')) open();
    });
    row.addEventListener('keydown', (event) => {
      if (event.target === row && (event.key === 'Enter' || event.key === ' ')) {
        event.preventDefault();
        open();
      }
    });
  });
}

function renderPredefinedAgents() {
  const host = document.querySelector('[data-predefined-rows]');
  if (!host) return;
  if (host.querySelector('[data-agent]')) {
    bindAgentRows();
    return;
  }
  host.innerHTML = PREDEFINED_MODULE_AGENTS.map(({ name, mode }) => {
    const href = `configuracion.html?agente=${encodeURIComponent(name)}`;
    const modeLabel = MODE_LABEL[mode] || MODE_LABEL.simple;
    return `<div class="agent-row" data-agent="${escapeHtml(name)}" data-mode="${escapeHtml(mode)}" tabindex="0">
      <strong><a href="${href}" style="color:inherit;text-decoration:none">${escapeHtml(name)}</a></strong>
      <span>${escapeHtml(modeLabel)}</span>
      <span>${escapeHtml(name)}</span>
      <span class="status">Listo</span>
      <span>Base vinculada</span>
    </div>`;
  }).join('');
  bindAgentRows();
}

function placeCustomHost(host) {
  const list = document.querySelector('[data-agent-list]');
  if (list?.parentElement && host) {
    list.insertAdjacentElement('afterend', host);
  }
}

function ensureHomeCustomHost() {
  let host = document.querySelector('[data-home-custom-agents]');
  if (host) return host;
  const catalog = document.querySelector('#inicio article.catalog');
  if (!catalog) return null;
  host = document.createElement('div');
  host.setAttribute('data-home-custom-agents', '');
  host.style.marginTop = '18px';
  catalog.appendChild(host);
  return host;
}

function renderHomeCustoms(drafts, remoteError) {
  const host = ensureHomeCustomHost();
  if (!host) return;
  if (!drafts.length) {
    host.innerHTML = remoteError
      ? `<p class="notice" role="status">${escapeHtml(remoteError)}</p>`
      : '';
    return;
  }
  host.innerHTML = `<span class="kicker">PERSONALIZADOS · ${drafts.length}</span>${drafts
    .map((d) => {
      const caps = (d.capabilities || []).map(capabilityLabel);
      const mark = escapeHtml(String(d.name || 'A').trim().charAt(0).toUpperCase() || 'A');
      const capsLabel = caps.length ? caps.join(', ') : 'Sin integraciones';
      return `<div class="agent">
        <span class="mark">${mark}</span>
        <div>
          <h3><a href="crear-agente.html?borrador=${encodeURIComponent(d.id)}" style="color:inherit;text-decoration:none">${escapeHtml(d.name || 'Sin nombre')}</a></h3>
          <p>${escapeHtml(d.objective || d.description || 'Agente personalizado guardado en Dynamo.')}</p>
        </div>
        <span class="badge">${escapeHtml(capsLabel)}</span>
      </div>`;
    })
    .join('')}`;
}

function updateHomeMetrics(customCount) {
  const active = document.querySelector('#inicio .metrics .metric strong');
  const hint = document.querySelector('#inicio .metrics .metric small');
  if (!active || !hint) return;
  const total = 10 + customCount;
  active.textContent = String(total);
  hint.textContent =
    customCount > 0
      ? `10 predeterminados + ${customCount} personalizado${customCount === 1 ? '' : 's'}`
      : 'Agentes predeterminados listos';
}

async function loadDrafts() {
  let drafts = [];
  let remoteError = '';
  try {
    const { listDrafts } = await import('./agent-builder-demo.mjs');
    drafts = listDrafts();
  } catch {
    /* borradores locales opcionales */
  }
  try {
    const { isAgentsApiConfigured, listRemoteAgents, agentToDraft } = await import('./agents-api.mjs');
    if (isAgentsApiConfigured()) {
      const remote = await listRemoteAgents();
      const mapped = remote.map((agent) => {
        const draft = agentToDraft(agent);
        const caps = (agent.tools || []).map((t) => t.name).filter(Boolean);
        return {
          ...draft,
          id: agent.agentId,
          remoteId: agent.agentId,
          name: agent.name || draft.name,
          objective: agent.objective || draft.objective || '',
          description: agent.description || draft.description || '',
          capabilities: caps.length ? caps : draft.capabilities || [],
          statusLabel: agent.status === 'draft' ? 'Borrador' : agent.status || draft.statusLabel,
        };
      });
      const byId = new Map(drafts.map((d) => [d.id, d]));
      mapped.forEach((d) => byId.set(d.id, d));
      drafts = [...byId.values()];
    }
  } catch (err) {
    remoteError = err?.message || 'No se pudo cargar Dynamo';
  }
  return { drafts, remoteError };
}

async function injectDrafts() {
  const { drafts, remoteError } = await loadDrafts();
  renderHomeCustoms(drafts, remoteError);
  updateHomeMetrics(drafts.length);

  const host = document.querySelector('[data-custom-agents]');
  if (!host) return;
  placeCustomHost(host);

  if (!drafts.length) {
    host.hidden = true;
    if (remoteError) {
      host.hidden = false;
      host.innerHTML = `<span class="kicker">AGENTES PERSONALIZADOS</span><p class="notice" role="status">${escapeHtml(remoteError)}</p>`;
    }
    return;
  }

  host.hidden = false;
  host.innerHTML = `<span class="kicker">AGENTES PERSONALIZADOS · ${drafts.length}</span>
    <div class="agents-list is-active" style="margin-top:12px">
      <div class="agent-row header"><span>Agente</span><span>Modo</span><span>Origen</span><span>Estado</span><span>Integraciones</span></div>
      <div data-draft-rows></div>
    </div>`;
  const tbody = host.querySelector('[data-draft-rows]');
  tbody.innerHTML = drafts
    .map((d) => {
      const caps = (d.capabilities || []).map(capabilityLabel);
      const capsLabel = caps.length ? caps.join(', ') : 'Ninguna';
      return `<div class="agent-row" role="row">
      <strong><a href="crear-agente.html?borrador=${encodeURIComponent(d.id)}" style="color:inherit;text-decoration:none">${escapeHtml(d.name || 'Sin nombre')}</a></strong>
      <span>${d.mode === 'orchestrator' ? 'Coordinador' : 'Agente simple'}</span>
      <span>Personalizado</span>
      <span class="status">${escapeHtml(d.statusLabel || 'Borrador')}</span>
      <span>${escapeHtml(capsLabel)}</span>
    </div>`;
    })
    .join('');
}

renderPredefinedAgents();
injectDrafts();
document.addEventListener('visibilitychange', () => {
  if (!document.hidden) injectDrafts();
});
