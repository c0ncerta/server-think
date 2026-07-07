interface SkeletonProps {
  className?: string;
}

export function Skeleton({ className = "" }: SkeletonProps) {
  return (
    <div
      className={`relative overflow-hidden rounded-lg bg-white/[0.06] ${className}`}
    >
      <div className="absolute inset-0 animate-shimmer bg-gradient-to-r from-transparent via-white/[0.04] to-transparent" />
    </div>
  );
}

export function SkeletonCard() {
  return (
    <div className="rounded-xl border border-white/[0.08] bg-white/[0.01] p-4">
      <div className="flex items-center gap-3">
        <Skeleton className="h-5 w-32" />
        <Skeleton className="h-5 w-20" />
      </div>
      <Skeleton className="mt-3 h-4 w-3/4" />
      <Skeleton className="mt-2 h-4 w-1/2" />
      <div className="mt-4 flex gap-2">
        <Skeleton className="h-8 w-24" />
        <Skeleton className="h-8 w-24" />
      </div>
    </div>
  );
}

export function SkeletonTable({ rows = 5, cols = 4 }: { rows?: number; cols?: number }) {
  return (
    <div className="rounded-xl border border-white/[0.08] bg-white/[0.01] overflow-hidden">
      <div className="border-b border-white/10 px-4 py-3 flex gap-4">
        {Array.from({ length: cols }).map((_, i) => (
          <Skeleton key={i} className="h-4 w-20" />
        ))}
      </div>
      {Array.from({ length: rows }).map((_, r) => (
        <div key={r} className="border-b border-white/5 px-4 py-3 flex gap-4">
          {Array.from({ length: cols }).map((_, c) => (
            <Skeleton key={c} className="h-4 w-16" />
          ))}
        </div>
      ))}
    </div>
  );
}

export function SkeletonCalendar() {
  return (
    <div className="rounded-xl border border-white/[0.08] bg-white/[0.01] overflow-hidden">
      <div className="grid grid-cols-7 border-b border-white/10 bg-black/30">
        {Array.from({ length: 7 }).map((_, i) => (
          <div key={i} className="px-2 py-2.5 flex justify-center">
            <Skeleton className="h-3 w-8" />
          </div>
        ))}
      </div>
      <div className="grid grid-cols-7">
        {Array.from({ length: 35 }).map((_, i) => (
          <div key={i} className="min-h-[100px] border-b border-r border-white/5 p-2">
            <Skeleton className="h-5 w-5 rounded-full" />
            {i % 3 === 0 ? <Skeleton className="mt-2 h-6 w-full" /> : null}
          </div>
        ))}
      </div>
    </div>
  );
}
