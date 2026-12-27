export function ErrorNote({ children }: { children: React.ReactNode }) {
  return <p role="alert" className="rounded-2xl bg-danger-soft px-4 py-3 text-sm font-medium text-danger">{children}</p>;
}
