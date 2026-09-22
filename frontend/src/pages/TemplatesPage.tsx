import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { Loading } from "../components/QueryState";
import {
  PROJECT_ROLE_LABELS,
  type ProjectRole,
  type ProjectTemplate,
  type ResourceType,
  type TemplateBody,
  type TemplateResource,
  type TemplateTask,
} from "../api/types";

const RESOURCE_LABELS: Record<ResourceType, string> = {
  domain: "Домен",
  hosting_account: "Хостинг / сервер",
  server: "Сервер",
  service: "Сервис",
  person: "Человек",
  other: "Другое",
};

const EMPTY_TASK: TemplateTask = {
  title: "",
  description: "",
  role: null,
  status: null,
  priority: "medium",
  type: "task",
  start_offset_days: null,
  due_offset_days: null,
  estimate: null,
  children: [],
};

function num(value: string): number | null {
  const n = Number(value);
  return value === "" || Number.isNaN(n) ? null : n;
}

/** Редактор шаблонов: менеджер подстраивает заготовки под свою студию. */
export default function TemplatesPage() {
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";
  const qc = useQueryClient();
  const [selected, setSelected] = useState<number | null>(null);
  const [draft, setDraft] = useState<ProjectTemplate | null>(null);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);

  const { data: templates, isLoading } = useQuery({
    queryKey: ["templates"],
    queryFn: () => api<ProjectTemplate[]>("/templates"),
  });

  useEffect(() => {
    if (selected === null && templates?.length) setSelected(templates[0].id);
  }, [templates, selected]);

  const current = useMemo(
    () => templates?.find((t) => t.id === selected),
    [templates, selected]
  );

  useEffect(() => {
    setDraft(current ? structuredClone(current) : null);
    setError("");
    setSaved(false);
  }, [current]);

  const invalidate = () => qc.invalidateQueries({ queryKey: ["templates"] });

  const save = useMutation({
    mutationFn: () =>
      api<ProjectTemplate>(`/templates/${draft!.id}`, {
        method: "PATCH",
        body: {
          name: draft!.name,
          description: draft!.description,
          mode: draft!.mode,
          body: draft!.body,
        },
      }),
    onSuccess: () => {
      invalidate();
      setSaved(true);
    },
    onError: (e: Error) => setError(e.message),
  });

  const duplicate = useMutation({
    mutationFn: () =>
      api<ProjectTemplate>(`/templates/${draft!.id}/duplicate`, { method: "POST" }),
    onSuccess: (t) => {
      invalidate();
      setSelected(t.id);
    },
    onError: (e: Error) => setError(e.message),
  });

  const reset = useMutation({
    mutationFn: () => api<ProjectTemplate>(`/templates/${draft!.id}/reset`, { method: "POST" }),
    onSuccess: (t) => {
      invalidate();
      setDraft(structuredClone(t));
    },
    onError: (e: Error) => setError(e.message),
  });

  const remove = useMutation({
    mutationFn: () => api(`/templates/${draft!.id}`, { method: "DELETE" }),
    onSuccess: () => {
      invalidate();
      setSelected(null);
    },
    onError: (e: Error) => setError(e.message),
  });

  const createNew = useMutation({
    mutationFn: () =>
      api<ProjectTemplate>("/templates", {
        method: "POST",
        body: {
          slug: `tpl-${Date.now().toString(36)}`,
          name: "Новый шаблон",
          description: "",
          mode: "simple",
          body: {
            statuses: [
              { name: "To Do", is_done: false },
              { name: "В работе", is_done: false },
              { name: "Готово", is_done: true },
            ],
            tasks: [],
            resources: [],
          },
        },
      }),
    onSuccess: (t) => {
      invalidate();
      setSelected(t.id);
    },
    onError: (e: Error) => setError(e.message),
  });

  if (isLoading) return <Loading />;

  const patchBody = (patch: Partial<TemplateBody>) =>
    setDraft((d) => (d ? { ...d, body: { ...d.body, ...patch } } : d));

  const patchTask = (index: number, patch: Partial<TemplateTask>) =>
    patchBody({
      tasks: draft!.body.tasks.map((t, i) => (i === index ? { ...t, ...patch } : t)),
    });

  const moveTask = (index: number, delta: number) => {
    const tasks = [...draft!.body.tasks];
    const to = index + delta;
    if (to < 0 || to >= tasks.length) return;
    [tasks[index], tasks[to]] = [tasks[to], tasks[index]];
    patchBody({ tasks });
  };

  const patchResource = (index: number, patch: Partial<TemplateResource>) =>
    patchBody({
      resources: draft!.body.resources.map((r, i) => (i === index ? { ...r, ...patch } : r)),
    });

  return (
    <div className="page">
      <div className="row between">
        <h1>Шаблоны проектов</h1>
        {isAdmin && (
          <button className="btn" onClick={() => createNew.mutate()}>
            + Новый шаблон
          </button>
        )}
      </div>
      <p className="muted">
        Заготовка под типовой заказ: колонки доски, задачи с ролями и сроками, полки под доступы.
        Правьте под себя — новые проекты будут создаваться уже по вашему процессу.
      </p>

      <div className="tpl-layout">
        <div className="card tpl-list">
          {(templates ?? []).map((t) => (
            <div
              key={t.id}
              className={`res-item ${selected === t.id ? "active" : ""}`}
              onClick={() => setSelected(t.id)}
            >
              <div>{t.name}</div>
              <div className="muted small">
                {t.slug}
                {t.is_builtin ? " · встроенный" : ""}
              </div>
            </div>
          ))}
          {templates?.length === 0 && <div className="muted">Шаблонов нет.</div>}
        </div>

        {draft && (
          <div className="card tpl-editor">
            <div className="form-grid">
              <label>
                Название
                <input
                  value={draft.name}
                  disabled={!isAdmin}
                  onChange={(e) => setDraft({ ...draft, name: e.target.value })}
                />
              </label>
              <label>
                Режим проекта
                <select
                  value={draft.mode}
                  disabled={!isAdmin}
                  onChange={(e) =>
                    setDraft({ ...draft, mode: e.target.value as ProjectTemplate["mode"] })
                  }
                >
                  <option value="simple">простой</option>
                  <option value="pro">продвинутый</option>
                </select>
              </label>
              <label className="span2">
                Описание
                <input
                  value={draft.description}
                  disabled={!isAdmin}
                  onChange={(e) => setDraft({ ...draft, description: e.target.value })}
                />
              </label>
            </div>

            <div className="tpl-section">
              <div className="side-caption">Колонки доски</div>
              {draft.body.statuses.map((st, i) => (
                <div key={i} className="row gap tpl-row">
                  <input
                    value={st.name}
                    disabled={!isAdmin}
                    onChange={(e) =>
                      patchBody({
                        statuses: draft.body.statuses.map((x, j) =>
                          j === i ? { ...x, name: e.target.value } : x
                        ),
                      })
                    }
                  />
                  <label className="row gap muted small">
                    <input
                      type="checkbox"
                      checked={st.is_done}
                      disabled={!isAdmin}
                      onChange={(e) =>
                        patchBody({
                          statuses: draft.body.statuses.map((x, j) =>
                            j === i ? { ...x, is_done: e.target.checked } : x
                          ),
                        })
                      }
                    />
                    завершающая
                  </label>
                  {isAdmin && (
                    <button
                      className="btn ghost xs"
                      onClick={() =>
                        patchBody({ statuses: draft.body.statuses.filter((_, j) => j !== i) })
                      }
                    >
                      ✕
                    </button>
                  )}
                </div>
              ))}
              {isAdmin && (
                <button
                  className="btn ghost xs"
                  onClick={() =>
                    patchBody({
                      statuses: [...draft.body.statuses, { name: "Новая колонка", is_done: false }],
                    })
                  }
                >
                  + колонка
                </button>
              )}
            </div>

            <div className="tpl-section">
              <div className="side-caption">Задачи ({draft.body.tasks.length})</div>
              <div className="muted small">
                Сроки — смещение в днях от даты старта проекта. Роль определяет, кому задача
                достанется при создании проекта.
              </div>
              {draft.body.tasks.map((t, i) => (
                <div key={i} className="tpl-task-row">
                  <input
                    className="grow"
                    value={t.title}
                    disabled={!isAdmin}
                    placeholder="Что сделать"
                    onChange={(e) => patchTask(i, { title: e.target.value })}
                  />
                  <select
                    value={t.role ?? ""}
                    disabled={!isAdmin}
                    onChange={(e) =>
                      patchTask(i, { role: (e.target.value || null) as ProjectRole | null })
                    }
                  >
                    <option value="">без роли</option>
                    {(Object.keys(PROJECT_ROLE_LABELS) as ProjectRole[]).map((r) => (
                      <option key={r} value={r}>
                        {PROJECT_ROLE_LABELS[r]}
                      </option>
                    ))}
                  </select>
                  <input
                    className="xs-num"
                    type="number"
                    title="Начало, дней от старта"
                    placeholder="нач."
                    value={t.start_offset_days ?? ""}
                    disabled={!isAdmin}
                    onChange={(e) => patchTask(i, { start_offset_days: num(e.target.value) })}
                  />
                  <input
                    className="xs-num"
                    type="number"
                    title="Срок, дней от старта"
                    placeholder="срок"
                    value={t.due_offset_days ?? ""}
                    disabled={!isAdmin}
                    onChange={(e) => patchTask(i, { due_offset_days: num(e.target.value) })}
                  />
                  <select
                    value={t.priority}
                    disabled={!isAdmin}
                    onChange={(e) =>
                      patchTask(i, { priority: e.target.value as TemplateTask["priority"] })
                    }
                  >
                    <option value="low">низкий</option>
                    <option value="medium">обычный</option>
                    <option value="high">высокий</option>
                    <option value="urgent">срочно</option>
                  </select>
                  {isAdmin && (
                    <>
                      <button className="btn ghost xs" onClick={() => moveTask(i, -1)}>
                        ↑
                      </button>
                      <button className="btn ghost xs" onClick={() => moveTask(i, 1)}>
                        ↓
                      </button>
                      <button
                        className="btn ghost xs"
                        onClick={() =>
                          patchBody({ tasks: draft.body.tasks.filter((_, j) => j !== i) })
                        }
                      >
                        ✕
                      </button>
                    </>
                  )}
                </div>
              ))}
              {isAdmin && (
                <button
                  className="btn ghost xs"
                  onClick={() => patchBody({ tasks: [...draft.body.tasks, { ...EMPTY_TASK }] })}
                >
                  + задача
                </button>
              )}
            </div>

            <div className="tpl-section">
              <div className="side-caption">Полки под доступы ({draft.body.resources.length})</div>
              <div className="muted small">
                Создаются пустыми: логины и пароли вписывает человек. {"{project}"} подставит
                название проекта. Отмеченные роли увидят секреты без отдельной выдачи прав.
              </div>
              {draft.body.resources.map((r, i) => (
                <div key={i} className="tpl-res-row">
                  <div className="row gap">
                    <select
                      value={r.type}
                      disabled={!isAdmin}
                      onChange={(e) => patchResource(i, { type: e.target.value as ResourceType })}
                    >
                      {(Object.keys(RESOURCE_LABELS) as ResourceType[]).map((t) => (
                        <option key={t} value={t}>
                          {RESOURCE_LABELS[t]}
                        </option>
                      ))}
                    </select>
                    <input
                      className="grow"
                      value={r.name}
                      disabled={!isAdmin}
                      onChange={(e) => patchResource(i, { name: e.target.value })}
                    />
                    {isAdmin && (
                      <button
                        className="btn ghost xs"
                        onClick={() =>
                          patchBody({ resources: draft.body.resources.filter((_, j) => j !== i) })
                        }
                      >
                        ✕
                      </button>
                    )}
                  </div>
                  <input
                    className="tpl-res-notes"
                    value={r.notes}
                    disabled={!isAdmin}
                    placeholder="Подсказка: что именно сюда вписать"
                    onChange={(e) => patchResource(i, { notes: e.target.value })}
                  />
                  <div className="row gap wrap role-checks">
                    <span className="muted small">видят:</span>
                    {(Object.keys(PROJECT_ROLE_LABELS) as ProjectRole[]).map((role) => (
                      <label key={role} className="row gap small">
                        <input
                          type="checkbox"
                          checked={r.roles.includes(role)}
                          disabled={!isAdmin}
                          onChange={(e) =>
                            patchResource(i, {
                              roles: e.target.checked
                                ? [...r.roles, role]
                                : r.roles.filter((x) => x !== role),
                            })
                          }
                        />
                        {PROJECT_ROLE_LABELS[role]}
                      </label>
                    ))}
                    {r.roles.length === 0 && (
                      <span className="muted small">все участники проекта</span>
                    )}
                  </div>
                </div>
              ))}
              {isAdmin && (
                <button
                  className="btn ghost xs"
                  onClick={() =>
                    patchBody({
                      resources: [
                        ...draft.body.resources,
                        {
                          type: "service",
                          name: "Новый доступ — {project}",
                          notes: "",
                          roles: [],
                          permission: "read",
                        },
                      ],
                    })
                  }
                >
                  + полка доступа
                </button>
              )}
            </div>

            {error && <div className="error">{error}</div>}
            {saved && <div className="muted small">Сохранено.</div>}

            {isAdmin && (
              <div className="row gap" style={{ marginTop: 12 }}>
                <button className="btn primary" onClick={() => save.mutate()}>
                  Сохранить
                </button>
                <button className="btn" onClick={() => duplicate.mutate()}>
                  Дублировать
                </button>
                {draft.is_builtin ? (
                  <button className="btn ghost" onClick={() => reset.mutate()}>
                    Сбросить к исходному
                  </button>
                ) : (
                  <button className="btn ghost" onClick={() => remove.mutate()}>
                    Удалить
                  </button>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
