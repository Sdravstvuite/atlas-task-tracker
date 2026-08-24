import { useState } from "react";
import { useOutletContext } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import type { CredentialMeta, CredentialReveal, Project, Resource } from "../../api/types";

export default function AccessTab() {
  const project = useOutletContext<Project>();
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";
  const qc = useQueryClient();
  const [resId, setResId] = useState("");

  const { data: linked } = useQuery({
    queryKey: ["project-resources", project.id],
    queryFn: () => api<Resource[]>(`/vault/projects/${project.id}/resources`),
  });
  const { data: allResources } = useQuery({
    queryKey: ["resources"],
    queryFn: () => api<Resource[]>("/vault/resources"),
    enabled: isAdmin,
  });

  const link = useMutation({
    mutationFn: () =>
      api(`/vault/resources/${resId}/link`, { method: "POST", body: { project_id: project.id } }),
    onSuccess: () => {
      setResId("");
      qc.invalidateQueries({ queryKey: ["project-resources", project.id] });
    },
  });

  return (
    <div className="card">
      <h3>Доступы проекта</h3>
      <p className="muted small">
        Ресурсы из модуля доступов, привязанные к проекту. Секреты видны по вашим правам; ИИ сюда доступа не имеет.
      </p>

      {(linked ?? []).map((r) => (
        <ResourceRow key={r.id} resource={r} />
      ))}
      {linked?.length === 0 && <div className="muted">Ресурсы не привязаны.</div>}

      {isAdmin && (
        <div className="row gap" style={{ marginTop: 12 }}>
          <select value={resId} onChange={(e) => setResId(e.target.value)}>
            <option value="">+ привязать ресурс</option>
            {(allResources ?? []).map((r) => (
              <option key={r.id} value={r.id}>
                {r.type}: {r.name}
              </option>
            ))}
          </select>
          <button className="btn primary" disabled={!resId} onClick={() => link.mutate()}>
            Привязать
          </button>
        </div>
      )}
    </div>
  );
}

function ResourceRow({ resource }: { resource: Resource }) {
  const [open, setOpen] = useState(false);
  const { data: creds } = useQuery({
    queryKey: ["creds", resource.id],
    queryFn: () => api<CredentialMeta[]>(`/vault/resources/${resource.id}/credentials`),
    enabled: open,
  });

  return (
    <div className="res-item-block">
      <div className="row between" onClick={() => setOpen((v) => !v)} style={{ cursor: "pointer" }}>
        <span>
          <span className={`tag ${resource.type}`}>{resource.type}</span> {resource.name}
        </span>
        <span className="muted">{open ? "▲" : "▼"}</span>
      </div>
      {open && (
        <div className="res-creds">
          {(creds ?? []).map((c) => (
            <CredentialRow key={c.id} cred={c} />
          ))}
          {creds?.length === 0 && <div className="muted small">Секретов нет.</div>}
        </div>
      )}
    </div>
  );
}

function CredentialRow({ cred }: { cred: CredentialMeta }) {
  const [secret, setSecret] = useState<Record<string, unknown> | null>(null);
  const reveal = useMutation({
    mutationFn: () => api<CredentialReveal>(`/vault/credentials/${cred.id}/reveal`),
    onSuccess: (d) => setSecret(d.secret),
  });
  return (
    <div className="cred-row">
      <div className="row between">
        <b>{cred.label}</b>
        <button className="btn ghost xs" onClick={() => (secret ? setSecret(null) : reveal.mutate())}>
          {secret ? "Скрыть" : "Показать"}
        </button>
      </div>
      {secret && <pre className="secret">{JSON.stringify(secret, null, 2)}</pre>}
    </div>
  );
}
