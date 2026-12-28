import { cn } from "@/lib/utils";
import { Arches } from "@/components/arches";
import { SiteNav } from "@/components/site-nav";

/** Every signed-in page: a warm rounded panel with the title, then the content.
    `named` is for titles people typed themselves, which can run long.
    `mint` is the lighter header of the Ask AI page. */
export function PageShell({ title, sub, action, named, mint, children, className }: {
  title: React.ReactNode; sub?: React.ReactNode; action?: React.ReactNode; named?: boolean; mint?: boolean; children: React.ReactNode; className?: string;
}) {
  return (
    <div className="min-h-screen">
      <SiteNav />
      <header className="mx-auto max-w-[88rem] px-3 pt-16 md:px-6">
        <div className={cn("relative overflow-hidden rounded-[2rem] md:rounded-[2.5rem]", mint ? "panel-mint" : "panel")}>
          <Arches mint={mint} className="absolute bottom-0 right-10 hidden h-full w-[42%] lg:block" />
          <div className="relative flex min-h-[13rem] flex-col justify-end px-6 pb-8 pt-10 md:min-h-[19rem] md:px-12 md:pb-12">
            <div className="lg:max-w-[52%]">
              <h1 className={cn("display", named ? "text-4xl md:text-6xl" : "text-5xl md:text-[5.25rem]")}>{title}</h1>
              {sub && <div className={cn("mt-4 max-w-lg text-lg leading-relaxed", mint ? "text-panel" : "text-panel-soft")}>{sub}</div>}
              {action && <div className="mt-7">{action}</div>}
            </div>
          </div>
        </div>
      </header>
      <main className={cn("mx-auto max-w-[88rem] px-5 pb-32 pt-10 md:px-[4.5rem] md:pb-24 md:pt-14", className)}>{children}</main>
    </div>
  );
}
