import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import {
  PROJECT_ROLE_LABELS,
  type ApplyTemplateResult,
  type Client,
  type Project,
  type ProjectRole,
  type ProjectTemplate,
  type TemplateTask,
  type User,
} from "../api/types";

const TRANSLIT: Record<string, string> = {
  а: "A", б: "B", в: "V", г: "G", д: "D", е: "E", ё: "E", ж: "ZH", з: "Z", и: "I",
  й: "Y", к: "K", л: "L", м: "M", н: "N", о: "O", п: "P", р: "R", с: "S", т: "T",
  у: "U", ф: "F", х: "H", ц: "C", ч: "CH", ш: "SH", щ: "SCH", ъ: "", ы: "Y", ь: "",
  э: "E", ю: "YU", я: "YA",
};

/** Ключ проекта из названия: «Сайт пекарни» → SAYTPEK. Пользователь может поправить. */
function suggestKey(name: string): string {
  const letters = [...name.toLowerCase()]
    .map((ch) => (TRANSLIT[ch] !== undefined ? TRANSLIT[ch] : /[a-z0-9]/.test(ch) ? ch : " "))
    .join("")
    .replace(/\s+/g, "");
  return letters.slice(0, 8).toUpperCase();
}

function countTasks(nodes: TemplateTask[]): number {
  return nodes.reduce((n, t) => n + 1 + countTasks(t.children ?? []), 0);
}

function today(): string {
  return new Date().toISOString().slice(0, 10);
}

/** Мастер «прилетело ТЗ → развернули проект»: заказчик + шаблон + команда + старт. */
export default function NewProjectModal({
  onClose,
  clientId: fixedClientId,
  clientName: fixedClientName,
}: {
  onClose: () => void;
  /** заданы, когда мастер открыт из карточки клиента — выбор заказчика тогда не нужен */
  clientId?: number;
  clientName?: string;
}) {
  const { user } = useAuth();
  const qc = useQueryClient();
  const navigate = useNavigate();

  const { data: templates } = useQuery({
    queryKey: ["templates"],
    queryFn: () => api<ProjectTemplate[]>("/templates"),
  });
  const { data: users } = useQuery({
    queryKey: ["users"],
    queryFn: () => api<User[]>("/users"),
  });
  const { data: clients } = useQuery({
    queryKey: ["clients"],
    queryFn: () => api<Client[]>("/clients"),
    enabled: fixedClientId === undefined,
  });

  const [templateId, setTemplateId] = useState<number | "blank" | null>(null);
  const [name, setName] = useState("");
  const [key, setKey] = useState("");
  const [keyTouched, setKeyTouched] = useState(false);
  const [description, setDescription] = useState("");
  const [startDate, setStartDate] = useState(today());
  const [withTasks, setWithTasks] = useState(true);
  const [withResources, setWithResources] = useState(true);
  const [roles, setRoles] = useState<Record<number, ProjectRole | "">>({});
  const [showTasks, setShowTasks] = useState(false);
  const [brief, setBrief] = useState("");
  // "" — без заказчика, "new" — завести карточку по имени, иначе id существующего
  const [clientChoice, setClientChoice] = useState<string>("");
  const [newClientName, setNewClientName] = useState("");
  const [error, setError] = useState("");

  // первый шаблон выбирается сам — чаще всего он и нужен
  useEffect(() => {
    if (templateId === null && templates && templates.length) setTemplateId(templates[0].id);
  }, [templates, templateId]);

  const template = useMemo(
    () => (typeof templateId === "number" ? templates?.find((t) => t.id === templateId) : undefined),
    [templates, templateId]
  );

  const members = useMemo(
    () =>
      Object.entries(roles)
        .filter(([, r]) => r)
        .map(([id, r]) => ({ user_id: Number(id), role: r as ProjectRole })),
    [roles]
  );

  const create = useMutation({
    mutationFn: async () => {
      if (template) {
        return api<ApplyTemplateResult>(`/templates/${template.id}/apply`, {
          method: "POST",
          body: {
            key,
            name,
            description,
            start_date: startDate || null,
            members,
            brief: brief.trim() || null,
            client_id: fixedClientId ?? (clientChoice && clientChoice !== "new" ? Number(clientChoice) : null),
            client_name: !fixedClientId && clientChoice === "new" ? newClientName.trim() || null : null,
            with_tasks: withTasks,
            with_resources: withResources,
          },
        });
      }
      const project = await api<Project>("/projects", {
        method: "POST",
        body: {
          key,
          name,
          description,
          mode: "simple",
          client_id:
            fixedClientId ?? (clientChoice && clientChoice !== "new" ? Number(clientChoice) : null),
        },
      });
      for (const m of members) {
        await api(`/projects/${project.id}/members`, { method: "POST", body: m });
      }
      return { project_key: project.key } as ApplyTemplateResult;
    },
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ["projects"] });
      qc.invalidateQueries({ queryKey: ["clients"] });
      qc.invalidateQueries({ queryKey: ["client-projects"] });
      onClose();
      navigate(`/projects/${res.project_key}`);
    },
    onError: (e: Error) => setError(e.message),
  });

  const clientReady = clientChoice !== "new" || newClientName.trim().length > 1;
  const canSubmit =
    name.trim().length > 1 && /^[A-Z0-9]{2,16}$/.test(key) && clientReady && !create.isPending;

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal wide" onClick={(e) => e.stopPropagation()}>
        <div className="row between">
          <h2>Новый проект</h2>
          <button className="btn ghost xs" onClick={onClose}>
            ✕
          </button>
        </div>

        <div className="tpl-picker">
          {(templates ?? []).map((t) => (
            <button
              key={t.id}
              className={`tpl-card ${templateId === t.id ? "active" : ""}`}
              onClick={() => setTemplateId(t.id)}
            >
              <div className="tpl-card-name">{t.name}</div>
              <div className="muted small">{t.description}</div>
              <div className="muted small tpl-card-meta">
                {countTasks(t.body.tasks)} задач · {t.body.resources.length} доступов
              </div>
            </button>
          ))}
          <button
            className={`tpl-card ${templateId === "blank" ? "active" : ""}`}
            onClick={() => setTemplateId("blank")}
          >
            <div className="tpl-card-name">Пустой проект</div>
            <div className="muted small">Только доска с колонками, без задач.</div>
          </button>
        </div>

        {fixedClientId !== undefined ? (
          <div className="muted small" style={{ marginTop: 8 }}>
            Заказчик: <b>{fixedClientName}</b>
          </div>
        ) : (
          <div className="row gap" style={{ marginTop: 10 }}>
            <label style={{ margin: 0 }}>
              Заказчик
              <select value={clientChoice} onChange={(e) => setClientChoice(e.target.value)}>
                <option value="">— внутренний проект —</option>
                {(clients ?? []).map((c) => (
                  <option key={c.id} value={String(c.id)}>
                    {c.name}
                  </option>
                ))}
                <option value="new">+ новый клиент…</option>
              </select>
            </label>
            {clientChoice === "new" && (
              <label className="grow" style={{ margin: 0 }}>
                Название клиента
                <input
                  value={newClientName}
                  placeholder="Пекарня «Колосок»"
                  onChange={(e) => setNewClientName(e.target.value)}
                />
              </label>
            )}
          </div>
        )}

        <div className="form-grid">
          <label>
            Название
            <input
              autoFocus
              value={name}
              placeholder="Сайт пекарни «Колосок»"
              onChange={(e) => {
                setName(e.target.value);
                if (!keyTouched) setKey(suggestKey(e.target.value));
              }}
            />
          </label>
          <label>
            Ключ задач
            <input
              value={key}
              placeholder="SITE1"
              onChange={(e) => {
                setKeyTouched(true);
                setKey(e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, ""));
              }}
            />
          </label>
          <label>
            Старт работ
            <input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} />
          </label>
          <label className="span2">
            Комментарий (например, контакт клиента)
            <input value={description} onChange={(e) => setDescription(e.target.value)} />
          </label>
        </div>

        {template && (
          <label>
            Текст ТЗ (необязательно) — ляжет в проект документом «Техническое задание»
            <textarea
              rows={4}
              value={brief}
              placeholder="Вставьте ТЗ клиента как есть, markdown поддерживается"
              onChange={(e) => setBrief(e.target.value)}
            />
          </label>
        )}

        <div className="tpl-section">
          <div className="side-caption">Команда и роли</div>
          <p className="muted small">
            Задачи шаблона раздаются по ролям, а доступы проекта открываются той роли, которой
            нужны. Вы — менеджер проекта по умолчанию.
          </p>
          <div className="role-list">
            {(users ?? [])
              .filter((u) => u.is_active && u.id !== user?.id)
              .map((u) => (
                <div key={u.id} className="row gap role-row">
                  <span className="role-name">{u.name}</span>
                  <select
                    value={roles[u.id] ?? ""}
                    onChange={(e) =>
                      setRoles((r) => ({ ...r, [u.id]: e.target.value as ProjectRole | "" }))
                    }
                  >
                    <option value="">не участвует</option>
                    {(Object.keys(PROJECT_ROLE_LABELS) as ProjectRole[]).map((r) => (
                      <option key={r} value={r}>
                        {PROJECT_ROLE_LABELS[r]}
                      </option>
                    ))}
                  </select>
                </div>
              ))}
          </div>
        </div>

        {template && (
          <div className="tpl-section">
            <label className="row gap">
              <input
                type="checkbox"
                checked={withTasks}
                onChange={(e) => setWithTasks(e.target.checked)}
              />
              Создать задачи ({countTasks(template.body.tasks)})
            </label>
            <label className="row gap">
              <input
                type="checkbox"
                checked={withResources}
                onChange={(e) => setWithResources(e.target.checked)}
              />
              Завести полки под доступы ({template.body.resources.length}): домен, хостинг, админка…
            </label>
            <button className="btn ghost xs" onClick={() => setShowTasks((v) => !v)}>
              {showTasks ? "Скрыть список задач" : "Показать, что будет создано"}
            </button>
            {showTasks && (
              <ul className="tpl-preview">
                {template.body.tasks.map((t, i) => (
                  <li key={i}>
                    {t.title}
                    {t.role && <span className="chip tiny">{PROJECT_ROLE_LABELS[t.role]}</span>}
                    {t.due_offset_days != null && (
                      <span className="muted small"> · срок +{t.due_offset_days} дн.</span>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}

        {error && <div className="error">{error}</div>}

        <div className="row end gap" style={{ marginTop: 12 }}>
          <button className="btn ghost" onClick={onClose}>
            Отмена
          </button>
          <button className="btn primary" disabled={!canSubmit} onClick={() => create.mutate()}>
            {create.isPending ? "Создаём…" : "Создать проект"}
          </button>
        </div>
      </div>
    </div>
  );
}
