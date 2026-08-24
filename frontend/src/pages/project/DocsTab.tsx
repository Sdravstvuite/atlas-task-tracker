import { useEffect, useMemo, useState } from "react";
import { useOutletContext, useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { api } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";

type DocLinkOut = { kind: string; target: string };
type TreeNodeT = { id: number; title: string; hidden: boolean; children: TreeNodeT[] };
type Project = { id: number };

type DocMeta = {
  id: number;
  project_id: number | null;
  parent_id: number | null;
  title: string;
  hidden_from_ai: boolean;
  updated_at: string;
};
type DocFullT = DocMeta & { body: string; links: DocLinkOut[] };

export default function DocsTab() {
  const project = useOutletContext<Project>();
  return <DocsRoot projectId={project.id} />;
}

export function DocsRoot({ projectId }: { projectId?: number }) {
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [openId, setOpenId] = useState<number | null>(null);

  const { data: docs } = useQuery({
    queryKey: ["docs", projectId ?? "global"],
    queryFn: () => api<DocMeta[]>(`/docs${projectId ? `?project_id=${projectId}` : ""}`),
  });
  const { data: doc } = useQuery({
    queryKey: ["doc", openId],
    queryFn: () => api<DocFullT>(`/docs/${openId}`),
    enabled: openId != null,
  });

  const [q, setQ] = useState("");
  const { data: hits } = useQuery({
    queryKey: ["doc-search", q, projectId ?? "global"],
    queryFn: () =>
      api<{ id: number; title: string; snippet: string }[]>(
        `/docs/search?q=${encodeURIComponent(q)}${projectId ? `&project_id=${projectId}` : ""}`
      ),
    enabled: q.trim().length > 1,
  });
  useEffect(() => {
    if (q.trim().length > 1) setOpenId(null);
  }, [q]);

  const invalidate = () => qc.invalidateQueries({ queryKey: ["docs", projectId ?? "global"] });

  const createDoc = useMutation({
    mutationFn: () => api<DocFullT>("/docs", { method: "POST", body: { title: "Новый документ", project_id: projectId ?? null } }),
    onSuccess: (d) => {
      invalidate();
      setOpenId(d.id);
    },
  });

  const tree = useMemo(() => buildTree(docs ?? []), [docs]);

  return (
    <div className="docs">
      <div className="docs-side card">
        <div className="row between">
          <h3>Документы</h3>
          <button className="btn primary xs" onClick={() => createDoc.mutate()}>
            +
          </button>
        </div>
        <input
          placeholder="поиск по тексту…"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          style={{ marginBottom: 8 }}
        />
        {q.trim().length > 1 ? (
          <div>
            {(hits ?? []).map((h) => (
              <div key={h.id} className="doc-hit" onClick={() => { setQ(""); setOpenId(h.id); }}>
                <b>{h.title}</b>
                <div className="muted small">{stripTags(h.snippet)}</div>
              </div>
            ))}
            {hits?.length === 0 && <div className="muted small">Ничего не найдено.</div>}
          </div>
        ) : (
          <div>
            {tree.map((n) => (
              <TreeNode key={n.id} node={n} depth={0} onOpen={(id) => { setQ(""); setOpenId(id); }} />
            ))}
            {docs?.length === 0 && <div className="muted small">Пока нет документов.</div>}
          </div>
        )}
      </div>

      <div className="docs-main card">
        {openId == null && <div className="muted center">Выбери документ слева или создай новый (+).</div>}
        {doc && (
          <DocEditor
            doc={doc}
            isAdmin={isAdmin}
            onChanged={invalidate}
            onOpenTask={(ref) => navigate("/my", { state: { openRef: ref } })}
            onOpenVault={(name) => navigate("/vault", { state: { highlightResource: name } })}
          />
        )}
      </div>
    </div>
  );
}

function stripTags(s: string) {
  return s.replace(/<<|>>/g, "").replace(/:::/g, "");
}

function buildTree(docs: DocMeta[]): TreeNodeT[] {
  const byParent = new Map<number | null, DocMeta[]>();
  for (const d of docs) {
    const k = d.parent_id ?? null;
    byParent.set(k, [...(byParent.get(k) ?? []), d]);
  }
  const render = (nodes: DocMeta[]): TreeNodeT[] =>
    nodes.map((d) => ({
      id: d.id,
      title: d.title,
      hidden: d.hidden_from_ai,
      children: render(byParent.get(d.id) ?? []),
    }));
  const roots = render(byParent.get(null) ?? []);
  // осиротевшие (родитель вне выборки) — приложим в конец
  const seen = new Set<number>();
  const walk = (ns: TreeNodeT[]) => ns.forEach((n) => { seen.add(n.id); walk(n.children); });
  walk(roots);
  const orphans = docs.filter((d) => !seen.has(d.id));
  return [...roots, ...render(orphans)];
}

function TreeNode({
  node,
  depth,
  onOpen,
}: {
  node: TreeNodeT;
  depth: number;
  onOpen: (id: number) => void;
}) {
  const [open, setOpen] = useState(depth < 2);
  return (
    <div>
      <div className="doc-tree-row" style={{ paddingLeft: depth * 14 }}>
        {node.children.length > 0 ? (
          <span className="muted" style={{ cursor: "pointer" }} onClick={() => setOpen(!open)}>
            {open ? "▼" : "▶"}
          </span>
        ) : (
          <span className="muted">·</span>
        )}
        <span className="link" onClick={() => onOpen(node.id)}>
          {node.title}
        </span>
        {node.hidden && <span title="скрыто от ИИ">🙈</span>}
      </div>
      {open && node.children.map((c) => <TreeNode key={c.id} node={c} depth={depth + 1} onOpen={onOpen} />)}
    </div>
  );
}

function DocEditor({
  doc,
  isAdmin,
  onChanged,
  onOpenTask,
  onOpenVault,
}: {
  doc: DocFullT;
  isAdmin: boolean;
  onChanged: () => void;
  onOpenTask: (ref: string) => void;
  onOpenVault: (name: string) => void;
}) {
  const qc = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [title, setTitle] = useState(doc.title);
  const [body, setBody] = useState(doc.body);
  useEffect(() => {
    setTitle(doc.title);
    setBody(doc.body);
    setEditing(false);
  }, [doc.id]);

  const save = useMutation({
    mutationFn: (payload: Record<string, unknown>) =>
      api<DocFullT>(`/docs/${doc.id}`, { method: "PATCH", body: payload }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["doc", doc.id] });
      onChanged();
    },
  });
  const del = useMutation({
    mutationFn: () => api(`/docs/${doc.id}`, { method: "DELETE" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["doc", doc.id] });
      onChanged();
      window.location.reload();
    },
  });

  return (
    <div>
      <div className="row between">
        {editing ? (
          <input value={title} onChange={(e) => setTitle(e.target.value)} style={{ flex: 1 }} />
        ) : (
          <h2>{doc.title}</h2>
        )}
        <span className="row gap">
          <label className="row gap muted small" style={{ cursor: "pointer" }} title="Документ не будет виден ИИ через MCP">
            <input
              type="checkbox"
              checked={doc.hidden_from_ai}
              onChange={(e) => save.mutate({ hidden_from_ai: e.target.checked })}
            />
            скрыть от ИИ 🙈
          </label>
          {editing ? (
            <button
              className="btn primary"
              onClick={() => {
                save.mutate({ title, body });
                setEditing(false);
              }}
            >
              Сохранить
            </button>
          ) : (
            <button className="btn" onClick={() => setEditing(true)}>
              Редактировать
            </button>
          )}
          {isAdmin && (
            <button
              className="btn ghost"
              title="удалить документ"
              onClick={() => window.confirm(`Удалить «${doc.title}»?`) && del.mutate()}
            >
              🗑
            </button>
          )}
        </span>
      </div>

      {editing ? (
        <>
          <div className="row gap" style={{ marginBottom: 4 }}>
            <button
              className="btn ghost xs"
              title="Скрыть выделенный/следующий текст от ИИ"
              onClick={() => setBody((b) => `${b}${b && !b.endsWith("\n") ? "\n" : ""}:::ai-hide\nскрытый текст\n:::\n`)}
            >
              🙈 скрыть от ИИ
            </button>
            <button
              className="btn ghost xs"
              title="Ссылка на задачу"
              onClick={() => {
                const ref = window.prompt("Ref задачи (например ATL-42):");
                if (ref) setBody((b) => `${b}[[task:${ref.trim()}]] `);
              }}
            >
              🗂 задача
            </button>
            <button
              className="btn ghost xs"
              title="Ссылка на ресурс Vault"
              onClick={() => {
                const name = window.prompt("Имя ресурса доступов:");
                if (name) setBody((b) => `${b}[[vault:${name.trim()}]] `);
              }}
            >
              🔐 ресурс
            </button>
          </div>
          <textarea rows={18} value={body} onChange={(e) => setBody(e.target.value)} style={{ width: "100%" }} />
          <p className="muted small">
            Markdown. Ссылки: <code>[[task:ATL-42]]</code>, <code>[[vault:имя-ресурса]]</code>. Скрыть фрагмент от
            ИИ: блок <code>:::ai-hide … :::</code>.
          </p>
        </>
      ) : (
        <div className="markdown doc-body">
          <ReactMarkdown
            remarkPlugins={[remarkGfm]}
            components={{
              // диплинки [[task:X]] / [[vault:X]] внутри абзацев рендерим как чипы
              text({ children }) {
                const raw = String(children);
                const parts = raw.split(/(\[\[(?:task|vault|doc):[^\]]+\]\])/g);
                if (parts.length === 1) return <>{children}</>;
                return (
                  <>
                    {parts.map((p, i) => {
                      const m = p.match(/^\[\[(task|vault|doc):([^\]]+)\]\]$/i);
                      if (!m) return <span key={i}>{p}</span>;
                      const [, kind, target] = m;
                      return (
                        <span
                          key={i}
                          className={`chip link`}
                          onClick={() =>
                            kind.toLowerCase() === "task"
                              ? onOpenTask(target)
                              : kind.toLowerCase() === "vault"
                                ? onOpenVault(target)
                                : undefined
                          }
                          title={
                            kind.toLowerCase() === "vault"
                              ? "Открыть в модуле доступов"
                              : kind.toLowerCase() === "doc"
                                ? "Другой документ"
                                : undefined
                          }
                        >
                          {kind === "task" ? "🗂" : kind === "vault" ? "🔐" : "📄"} {target}
                        </span>
                      );
                    })}
                  </>
                );
              },
            }}
          >
            {doc.body}
          </ReactMarkdown>
        </div>
      )}

      {doc.links.length > 0 && (
        <div className="doc-links muted small">
          Отметки:{" "}
          {doc.links.map((l, i) => (
            <span key={i} className={`chip ${l.kind === "task" ? "link" : ""}`}>
              {l.kind === "task" ? "🗂" : l.kind === "vault" ? "🔐" : "📄"} {l.target}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}
