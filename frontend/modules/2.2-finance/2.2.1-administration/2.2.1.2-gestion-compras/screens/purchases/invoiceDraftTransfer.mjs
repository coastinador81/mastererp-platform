let pendingDraft = null;

export function stageInvoiceDraft(draft) {
  pendingDraft = draft;
}

export function takeInvoiceDraft(scope) {
  if (!pendingDraft || pendingDraft.scope !== scope) return null;
  const draft = pendingDraft;
  pendingDraft = null;
  return draft;
}
