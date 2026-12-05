import { Link } from "react-router";

export function NotFoundPage() {
  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col items-center justify-center gap-4 px-4 text-center">
      <h1 className="text-2xl font-extrabold">Страница не найдена</h1>
      <Link
        to="/"
        className="rounded-xl bg-brand-500 px-5 py-3 font-bold text-white hover:bg-brand-600"
      >
        На главную
      </Link>
    </main>
  );
}
