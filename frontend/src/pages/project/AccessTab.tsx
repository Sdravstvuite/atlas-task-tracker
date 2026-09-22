import { useState } from "react";
import { useOutletContext } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import { AddCredential, CredentialRow } from "../../components/vault/CredentialBits";
import {
  PROJECT_ROLE_LABELS,
  type CredentialMeta,
  type Project,
  type ProjectRole,
  type Resource,
  type ResourceType,
  type RoleGrant,
} from "../../api/types";

const NEW_RESOURCE_TYPES: { type: ResourceType; label: string }[] = [
  { type: "domain", label: "Домен" },
  { type: "hosting_account", label: "Хостинг / сервер" },
  { type: "service", label: "Сервис (админка, репозиторий, аналитика)" },
  { type: "person", label: "Контакт клиента" },
  { type: "other", label: "Другое" },
];

export default function AccessTab() {
  const project = useOutletContext<Project>();
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";
  const qc = useQueryClient();
  const [resId, setResId] = useState("");
  const [newType, setNewType] = useState<ResourceType>("service");
  const [newName, setNewName] = useState("");
  const [error, setError] = useState("");

  const { data: linked } = useQuery({
    queryKey: ["project-resources", project.id],
    queryFn: () => api<Resource[]>(`/vault/projects/${project.id}/resources`),
  });
  const { data: allResources } = useQuery({
    queryKey: ["resources"],
    queryFn: () => api<Resource[]>("/vault/resources"),
    enabled: isAdmin,
  });

  const refresh = () => qc.invalidateQueries({ queryKey: ["project-resources", project.id] });

  const link = useMutation({
    mutationFn: () =>
      api(`/vault/resources/${resId}/link`, { method: "POST", body: { project_id: project.id } }),
    onSuccess: () => {
      setResId("");
      refresh();
    },
  });

  /** Новая полка прямо из проекта: создать → привязать → открыть всем участникам. */
  const createResource = useMutation({
    mutationFn: async () => {
      const res = await api<Resource>("/vault/resources", {
        method: "POST",
        body: { type: newType, name: newName, notes: "" },
      });
      await api(`/vault/resources/${res.id}/link`, {
        method: "POST",
        body: { project_id: project.id },
      });
      await api(`/access/resources/${res.id}/role-grants`, {
        method: "POST",
        body: { project_id: project.id, role: null, permission: "read" },
      });
      return res;
    },
    onSuccess: () => {
      setNewName("");
      setError("");
      refresh();
      qc.invalidateQueries({ queryKey: ["resources"] });
    },
    onError: (e: Error) => setError(e.message),
  });

  return (
    <div className="card">
      <h3>Доступы проекта</h3>
      <p className="muted small">
        Логины, пароли и адреса по этому проекту. Видимость — по роли в проекте (вкладка
        «Участники»). Секреты зашифрованы, ИИ к ним доступа не имеет.
      </p>

      {(linked ?? []).map((r) => (
        <ResourceRow key={r.id} resource={r} projectId={project.id} isAdmin={isAdmin} />
      ))}
      {linked?.length === 0 && (
        <div className="muted">Пока пусто — заведите домен, хостинг или админку ниже.</div>
      )}

      {isAdmin && (
        <div className="tpl-section">
          <div className="side-caption">Новая полка доступа</div>
          <div className="row gap wrap">
            <select value={newType} onChange={(e) => setNewType(e.target.value as ResourceType)}>
              {NEW_RESOURCE_TYPES.map((t) => (
                <option key={t.type} value={t.type}>
                  {t.label}
                </option>
              ))}
            </select>
            <input
              className="grow"
              placeholder={`Например: Админка сайта — ${project.name}`}
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
            />
            <button
              className="btn primary"
              disabled={newName.trim().length < 2 || createResource.isPending}
              onClick={() => createResource.mutate()}
            >
              Создать
            </button>
          </div>
          <div className="muted small">Видна всем участникам проекта; роли можно сузить ниже.</div>
          {error && <div className="error">{error}</div>}

          <div className="row gap" style={{ marginTop: 12 }}>
            <select value={resId} onChange={(e) => setResId(e.target.value)}>
              <option value="">+ привязать существующий ресурс</option>
              {(allResources ?? [])
                .filter((r) => !(linked ?? []).some((l) => l.id === r.id))
                .map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.type}: {r.name}
                  </option>
                ))}
            </select>
            <button className="btn" disabled={!resId} onClick={() => link.mutate()}>
              Привязать
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

function ResourceRow({
  resource,
  projectId,
  isAdmin,
}: {
  resource: Resource;
  projectId: number;
  isAdmin: boolean;
}) {
  const [open, setOpen] = useState(false);
  const qc = useQueryClient();
  const { data: creds } = useQuery({
    queryKey: ["creds", resource.id],
    queryFn: () => api<CredentialMeta[]>(`/vault/resources/${resource.id}/credentials`),
    enabled: open,
  });
  const { data: grants } = useQuery({
    queryKey: ["role-grants", resource.id],
    queryFn: () => api<RoleGrant[]>(`/access/resources/${resource.id}/role-grants`),
    enabled: open && isAdmin,
  });

  const del = useMutation({
    mutationFn: (credId: number) => api(`/vault/credentials/${credId}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["creds", resource.id] }),
  });

  const setRole = useMutation({
    mutationFn: ({ role, on }: { role: ProjectRole | null; on: boolean }) => {
      if (on) {
        return api(`/access/resources/${resource.id}/role-grants`, {
          method: "POST",
          body: { project_id: projectId, role, permission: "read" },
        });
      }
      const g = (grants ?? []).find((x) => x.project_id === projectId && x.role === role);
      return g ? api(`/access/role-grants/${g.id}`, { method: "DELETE" }) : Promise.resolve();
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["role-grants", resource.id] });
      qc.invalidateQueries({ queryKey: ["project-resources", projectId] });
    },
  });

  const projectGrants = (grants ?? []).filter((g) => g.project_id === projectId);
  const openToAll = projectGrants.some((g) => g.role === null);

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
            <CredentialRow
              key={c.id}
              cred={c}
              isAdmin={isAdmin}
              onDeleted={() => del.mutate(c.id)}
            />
          ))}
          {creds?.length === 0 && (
            <div className="muted small">Логинов пока нет — добавьте ниже.</div>
          )}

          {isAdmin && (
            <>
              <div className="row gap wrap role-checks" style={{ marginTop: 10 }}>
                <span className="muted small">видят в этом проекте:</span>
                <label className="row gap small">
                  <input
                    type="checkbox"
                    checked={openToAll}
                    onChange={(e) => setRole.mutate({ role: null, on: e.target.checked })}
                  />
                  все участники
                </label>
                {!openToAll &&
                  (Object.keys(PROJECT_ROLE_LABELS) as ProjectRole[]).map((role) => (
                    <label key={role} className="row gap small">
                      <input
                        type="checkbox"
                        checked={projectGrants.some((g) => g.role === role)}
                        onChange={(e) => setRole.mutate({ role, on: e.target.checked })}
                      />
                      {PROJECT_ROLE_LABELS[role]}
                    </label>
                  ))}
              </div>
              <AddCredential resourceId={resource.id} />
            </>
          )}
        </div>
      )}
    </div>
  );
}
