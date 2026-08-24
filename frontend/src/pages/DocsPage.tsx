import { DocsRoot } from "./project/DocsTab";

export default function DocsPage() {
  return (
    <div className="page wide">
      <h1>Документация</h1>
      <p className="muted small">Личные и командные заметки вне проектов. Markdown, поиск, «скрыть от ИИ».</p>
      <DocsRoot />
    </div>
  );
}
