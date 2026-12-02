import { useHealth } from "@/api/health";

type Tone = "ok" | "warn" | "error" | "pending";

const toneClasses: Record<Tone, string> = {
  ok: "bg-brand-500",
  warn: "bg-accent-500",
  error: "bg-red-600",
  pending: "bg-ink-muted/40 animate-pulse",
};

export function ApiStatus() {
  const { data, isPending, isError } = useHealth();

  let tone: Tone = "pending";
  let label = "Проверяем сервер…";
  if (isError) {
    tone = "error";
    label = "Сервер недоступен";
  } else if (data?.status === "ok") {
    tone = "ok";
    label = `Сервер работает · v${data.version}`;
  } else if (data) {
    tone = "warn";
    label = "Сервер работает, но база данных недоступна";
  }

  return (
    <p
      role="status"
      className="inline-flex items-center gap-2 rounded-full bg-white px-4 py-2 text-sm text-ink-muted shadow-sm"
    >
      <span
        aria-hidden="true"
        className={`size-2.5 rounded-full ${toneClasses[tone]}`}
      />
      {isPending ? "Проверяем сервер…" : label}
    </p>
  );
}
