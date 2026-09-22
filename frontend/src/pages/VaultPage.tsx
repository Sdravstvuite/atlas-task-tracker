import { useMemo, useState } from "react";
import { useLocation } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { AddCredential, CredentialRow } from "../components/vault/CredentialBits";
import type { CredentialMeta, Grant, Project, Resource, User } from "../api/types";

const TYPES = ["server", "domain", "hosting_account", "person", "service", "other"];

export default function VaultPage() {
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";
  const qc = useQueryClient();
  const location = useLocation() as { state?: { highlightResource?: string } };
  const highlight = location.state?.highlightResource ?? null;
  const [openProject, setOpenProject] = useState<number | "none" | null>(null);
  const [highlightName, setHighlightName] = useState<string | null>(highlight);

  const { data: resources } = useQuery({
    queryKey: ["resources"],
    queryFn: () => api<Resource[]>("/vault/resources"),
  });
  const { data: projects } = useQuery({
    queryKey: ["projects"],
    queryFn: () => api<Project[]>("/projects"),
  });

  // связи ресурс↔проект: тянем ресурсы каждого проекта (масштаб демо невелик)
  const { data: links } = useQuery({
    queryKey: ["project-resources-all", (projects ?? []).map((p) => p.id).join(",")],
    queryFn: async () => {
      const out: Record<number, number[]> = {};
      for (const p of projects ?? []) {
        const rs = await api<Resource[]>(`/vault/projects/${p.id}/resources`);
        out[p.id] = rs.map((r) => r.id);
      }
      return out;
    },
    enabled: !!projects && projects.length > 0,
  });

  const byProject = useMemo(() => {
    const res = resources ?? [];
    const grouped = new Set<number>();
    for (const ids of Object.values(links ?? {})) ids.forEach((id) => grouped.add(id));
    return {
      groups: (projects ?? []).map((p) => ({
        project: p,
        items: res.filter((r) => (links ?? {})[p.id]?.includes(r.id)),
      })),
      unlinked: res.filter((r) => !grouped.has(r.id)),
    };
  }, [resources, projects, links]);

  const [nType, setNType] = useState("server");
  const [nname, setNName] = useState("");
  const createRes = useMutation({
    mutationFn: () => api<Resource>("/vault/resources", { method: "POST", body: { type: nType, name: nname } }),
    onSuccess: () => {
      setNName("");
      qc.invalidateQueries({ queryKey: ["resources"] });
    },
  });
  const deleteRes = useMutation({
    mutationFn: (id: number) => api(`/vault/resources/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      setOpenProject(null);
      qc.invalidateQueries({ queryKey: ["resources"] });
      qc.invalidateQueries({ queryKey: ["project-resources-all"] });
    },
  });

  return (
    <div className="vault">
      <div className="vault-list card">
        <h2>Модуль доступов</h2>
        <p className="muted small">
          Секреты по проектам. Раскрой проект → выбери ресурс → покажи и скопируй нужное.
          Пароли скрыты, но копируются. ИИ сюда доступа не имеет.
        </p>

        {byProject.groups.map(({ project, items }) => (
          <div key={project.id} className="proj-group">
            <div
              className="row between proj-head"
              style={{ cursor: "pointer" }}
              onClick={() => setOpenProject(openProject === project.id ? null : project.id)}
            >
              <b>
                {openProject === project.id ? "▼" : "▶"} {project.key} — {project.name}
              </b>
              <span className="muted small">{items.length}</span>
            </div>
            {openProject === project.id &&
              items.map((r) => (
                <ResourceBlock
                  key={r.id}
                  resource={r}
                  isAdmin={isAdmin}
                  highlighted={highlightName === r.name}
                  onClearHighlight={() => setHighlightName(null)}
                  onDelete={() => deleteRes.mutate(r.id)}
                />
              ))}
            {openProject === project.id && items.length === 0 && (
              <div className="muted small">К проекту ресурсы не привязаны.</div>
            )}
          </div>
        ))}

        {byProject.unlinked.length > 0 && (
          <div className="proj-group">
            <div
              className="row between proj-head"
              style={{ cursor: "pointer" }}
              onClick={() => setOpenProject(openProject === "none" ? null : "none")}
            >
              <b>{openProject === "none" ? "▼" : "▶"} Без проекта</b>
              <span className="muted small">{byProject.unlinked.length}</span>
            </div>
            {openProject === "none" &&
              byProject.unlinked.map((r) => (
                <ResourceBlock key={r.id} resource={r} isAdmin={isAdmin} onDelete={() => deleteRes.mutate(r.id)} />
              ))}
          </div>
        )}

        {(resources ?? []).length === 0 && <div className="muted">Пока пусто.</div>}

        {isAdmin && (
          <div className="new-res">
            <select value={nType} onChange={(e) => setNType(e.target.value)}>
              {TYPES.map((t) => (
                <option key={t}>{t}</option>
              ))}
            </select>
            <input placeholder="Название" value={nname} onChange={(e) => setNName(e.target.value)} />
            <button className="btn primary" disabled={!nname} onClick={() => createRes.mutate()}>
              + Ресурс
            </button>
          </div>
        )}
      </div>

      <div className="vault-detail" />
    </div>
  );
}

function ResourceBlock({
  resource,
  isAdmin,
  highlighted,
  onClearHighlight,
  onDelete,
}: {
  resource: Resource;
  isAdmin: boolean;
  highlighted?: boolean;
  onClearHighlight?: () => void;
  onDelete: () => void;
}) {
  const qc = useQueryClient();
  const [open, setOpen] = useState(!!highlighted);
  const { data: creds } = useQuery({
    queryKey: ["creds", resource.id],
    queryFn: () => api<CredentialMeta[]>(`/vault/resources/${resource.id}/credentials`),
    enabled: open,
  });
  const delCred = useMutation({
    mutationFn: (id: number) => api(`/vault/credentials/${id}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["creds", resource.id] }),
  });

  return (
    <div
      className="res-item-block"
      style={highlighted ? { outline: "2px solid var(--accent, #4f8cff)", borderRadius: 8 } : undefined}
    >
      <div className="row between" style={{ cursor: "pointer", paddingLeft: 14 }} onClick={() => setOpen((v) => !v)}>
        <span>
          <span className={`tag ${resource.type}`}>{resource.type}</span> {resource.name}
        </span>
        <span className="row gap">
          {highlighted && (
            <button
              className="btn ghost xs"
              title="снять подсветку"
              onClick={(e) => {
                e.stopPropagation();
                onClearHighlight?.();
              }}
            >
              ✕
            </button>
          )}
          <span className="muted">{open ? "▲" : "▼"}</span>
        </span>
      </div>
      {open && (
        <div className="res-creds" style={{ paddingLeft: 24 }}>
          {(creds ?? []).map((c) => (
            <CredentialRow key={c.id} cred={c} onDeleted={() => delCred.mutate(c.id)} isAdmin={isAdmin} />
          ))}
          {creds?.length === 0 && <div className="muted small">Секретов нет.</div>}
          {isAdmin && <AddCredential resourceId={resource.id} />}
        </div>
      )}
      {open && isAdmin && <GrantEditor resourceId={resource.id} />}
      {open && isAdmin && (
        <button className="btn ghost xs" style={{ marginLeft: 24 }} onClick={onDelete}>
          удалить ресурс
        </button>
      )}
    </div>
  );
}

function GrantEditor({ resourceId }: { resourceId: number }) {
  const qc = useQueryClient();
  const { data: grants } = useQuery({
    queryKey: ["grants", resourceId],
    queryFn: () => api<Grant[]>(`/access/resources/${resourceId}/grants`),
  });
  const { data: users } = useQuery({ queryKey: ["users"], queryFn: () => api<User[]>("/users") });
  const [uid, setUid] = useState("");
  const [perm, setPerm] = useState("read");

  const grant = useMutation({
    mutationFn: () =>
      api(`/access/resources/${resourceId}/grants`, {
        method: "POST",
        body: { user_id: Number(uid), permission: perm },
      }),
    onSuccess: () => {
      setUid("");
      qc.invalidateQueries({ queryKey: ["grants", resourceId] });
    },
  });
  const revoke = useMutation({
    mutationFn: (userId: number) =>
      api(`/access/resources/${resourceId}/grants/${userId}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["grants", resourceId] }),
  });

  const nameOf = (id: number) => users?.find((u) => u.id === id)?.name ?? `#${id}`;

  return (
    <details className="grants" style={{ marginLeft: 24 }}>
      <summary className="muted small" style={{ cursor: "pointer" }}>
        Доступ (кто видит ресурс)
      </summary>
      {(grants ?? []).map((g) => (
        <div key={g.id} className="row between grant-row">
          <span>
            {nameOf(g.user_id)} — <b>{g.permission}</b>
          </span>
          <button className="btn ghost xs" onClick={() => revoke.mutate(g.user_id)}>
            Отозвать
          </button>
        </div>
      ))}
      {(grants ?? []).length === 0 && <div className="muted small">Грантов нет — только админы.</div>}
      <div className="row gap">
        <select value={uid} onChange={(e) => setUid(e.target.value)}>
          <option value="">— пользователь —</option>
          {(users ?? []).map((u) => (
            <option key={u.id} value={u.id}>
              {u.name}
            </option>
          ))}
        </select>
        <select value={perm} onChange={(e) => setPerm(e.target.value)}>
          <option value="read">read</option>
          <option value="manage">manage</option>
        </select>
        <button className="btn xs" disabled={!uid} onClick={() => grant.mutate()}>
          Выдать
        </button>
      </div>
    </details>
  );
}
