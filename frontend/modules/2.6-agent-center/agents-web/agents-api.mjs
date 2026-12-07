import { getAgentsApiBase, isAgentsApiConfigured } from './agents-api-config.mjs';

async function request(method, path, body) {
  const base = getAgentsApiBase();
  if (!base) throw new Error('API no configurada');
  const url = `${base}${path}`;
  let res;
  try {
    res = await fetch(url, {
      method,
      headers: body ? { 'Content-Type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch (err) {
    throw new Error(`Sin respuesta de ${url} (${err.message || 'red/CORS'}). Revisa Function URL y CORS_ALLOWED_ORIGINS.`);
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.message || data.error || data.code || `HTTP ${res.status} en ${path}`);
  }
  return data;
}

export function draftToAgentPayload(draft) {
  return {
    name: String(draft.name || 'Agente sin nombre').trim() || 'Agente sin nombre',
    description: String(draft.description || ''),
    agentMode: draft.mode === 'orchestrator' ? 'orchestrator' : 'simple',
    templateId: draft.templateId || 'blank',
    module: draft.module || '',
    objective: String(draft.objective || ''),
    provider: draft.provider || 'bedrock',
    modelId: draft.modelId || 'anthropic.claude-3-5-sonnet-20241022-v2:0',
    instructions: String(draft.objective || draft.description || ''),
    tools: (draft.capabilities || []).map((id) => ({
      name: id,
      description: '',
      type: 'action_group',
      schema: {},
    })),
    knowledgeBases: (draft.selectedBaseIds || []).map((id) => ({
      name: id,
      source: id,
      description: '',
    })),
    connections: [],
    memory: { enabled: false, retentionDays: 30 },
    guardrails: {
      enabled: Boolean(draft.approvalRequired),
      policyId: '',
      blockedTopics: [],
    },
    approvals: {
      requireHuman: Boolean(draft.approvalRequired),
      topics: draft.approvalActions || [],
    },
    status: 'draft',
    stepCompleted: Number(draft.step || 0),
    builderDraft: structuredClone(draft),
  };
}

export function agentToDraft(agent) {
  if (agent?.builderDraft && typeof agent.builderDraft === 'object' && Object.keys(agent.builderDraft).length) {
    return { ...agent.builderDraft, id: agent.agentId, remoteId: agent.agentId };
  }
  return {
    id: agent.agentId,
    remoteId: agent.agentId,
    name: agent.name || '',
    description: agent.description || '',
    mode: agent.agentMode === 'orchestrator' ? 'orchestrator' : 'simple',
    objective: agent.objective || '',
    capabilities: (agent.tools || []).map((t) => t.name).filter(Boolean),
    selectedBaseIds: (agent.knowledgeBases || []).map((k) => k.name).filter(Boolean),
    statusLabel: agent.status === 'draft' ? 'Borrador' : agent.status,
    origin: 'custom',
  };
}

export async function pingAgentsApi() {
  if (!isAgentsApiConfigured()) return { ok: false, mode: 'off' };
  const data = await request('GET', '/health');
  return { ok: Boolean(data.ok), mode: 'remote', ...data };
}

export async function listRemoteAgents() {
  if (!isAgentsApiConfigured()) return [];
  const data = await request('GET', '/agents');
  return data.agents || [];
}

export async function saveRemoteAgent(draft) {
  const payload = draftToAgentPayload(draft);
  if (draft.remoteId || (draft.id && !String(draft.id).startsWith('demo-draft-'))) {
    const id = draft.remoteId || draft.id;
    const data = await request('PUT', `/agents/${id}`, payload);
    return data.agent;
  }
  const data = await request('POST', '/agents', payload);
  return data.agent;
}

export { isAgentsApiConfigured, getAgentsApiBase };
