import React, { useState } from "react";

export default function RouteArchiveAction({ runtime, route, writable, onArchived, onError }) {
  const [reason, setReason] = useState("");
  const [saving, setSaving] = useState(false);
  if (!writable || route.archived_at) return null;
  const active = ["PLANNED", "ASSIGNED", "IN_ROUTE"].includes(route.status);
  const archive = async () => {
    const value = reason.trim();
    if (value.length < 3) return onError("Indica el motivo para archivar la ruta.");
    setSaving(true);
    try {
      const archived = await runtime.request(runtime.api + `/v1/companies/${runtime.company}/routes/${route.id}/archive`, {
        method: "POST",
        headers: { "X-Tenant-Id": runtime.tenant, "Content-Type": "application/json" },
        body: JSON.stringify({ version: route.version, reason: value }),
      });
      onArchived(archived);
    } catch (problem) {
      onError(problem.message);
    } finally {
      setSaving(false);
    }
  };
  return (
    <div className="route-archive-action">
      <h3>{active ? "Cancelar y archivar ruta" : "Archivar ruta"}</h3>
      <p>{active ? "Libera al repartidor y devuelve a Listo los pedidos pendientes." : "La oculta del directorio operativo sin borrar su historial."}</p>
      <label>Motivo<input maxLength={300} value={reason} onChange={(event) => setReason(event.target.value)} placeholder="Ej. Datos operativos eliminados" /></label>
      <button type="button" className="danger" disabled={saving || reason.trim().length < 3} onClick={archive}>{saving ? "Archivando…" : active ? "Cancelar y archivar" : "Archivar"}</button>
    </div>
  );
}
