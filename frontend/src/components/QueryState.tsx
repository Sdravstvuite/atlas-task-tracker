export function Loading({ text = "Загрузка…" }: { text?: string }) {
  return <div className="muted center">{text}</div>;
}

export function ErrorState({
  error,
  onRetry,
}: {
  error: unknown;
  onRetry?: () => void;
}) {
  const message = error instanceof Error ? error.message : "Не удалось загрузить данные";
  return (
    <div className="card error-state">
      <div className="error">⚠ {message}</div>
      <p className="muted small">
        Проверьте, что backend доступен (по умолчанию http://localhost:8000). Затем повторите.
      </p>
      {onRetry && (
        <button className="btn primary" onClick={onRetry}>
          Повторить
        </button>
      )}
    </div>
  );
}
