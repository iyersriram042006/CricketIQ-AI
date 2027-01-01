const pulse = "animate-pulse rounded-md bg-surface-container";

function Line({ width = "w-32", height = "h-4" }) {
  return <div className={`${pulse} ${height} ${width}`} />;
}

function MetricCards({ count = 6 }) {
  return <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
    {Array.from({ length: count }, (_, index) => <div key={index} className="space-y-3 rounded-lg border border-border-subtle bg-surface p-4"><Line width="w-20" height="h-3" /><Line width="w-24" height="h-7" /></div>)}
  </div>;
}

function Panel({ lines = 4, className = "" }) {
  return <div className={`space-y-4 rounded-lg border border-border-subtle bg-surface p-4 sm:p-6 ${className}`}>
    <Line width="w-40" height="h-6" />
    {Array.from({ length: lines }, (_, index) => <Line key={index} width={index % 2 ? "w-3/4" : "w-full"} />)}
  </div>;
}

export function PhaseAnalyticsLoading() {
  return <div role="status" aria-busy="true" aria-live="polite" className="flex min-w-0 flex-col gap-6">
    <span className="sr-only">Loading phase analytics...</span>
    <div aria-hidden="true" className="flex min-w-0 flex-col gap-6">
      <Panel lines={5} className="bg-surface-low" />
      <div className="grid min-w-0 gap-4 lg:grid-cols-3">{Array.from({ length: 3 }, (_, index) => <Panel key={index} lines={9} />)}</div>
      <div className="grid min-w-0 gap-4 lg:grid-cols-3">{Array.from({ length: 3 }, (_, index) => <Panel key={index} lines={5} />)}</div>
      <Panel lines={4} />
    </div>
  </div>;
}

function TabLoading({ tab }) {
  if (tab === "phases") return <><Panel lines={2} /><PhaseAnalyticsLoading /></>;
  if (tab === "overview") return <div className="flex min-w-0 flex-col gap-6">
    <div className="space-y-3"><Line width="w-48" height="h-7" /><MetricCards /></div>
    <div className="grid min-w-0 gap-4 lg:grid-cols-3">{Array.from({ length: 3 }, (_, index) => <Panel key={index} />)}</div>
    <Panel lines={3} />
    <Panel lines={8} />
    <div className="grid min-w-0 gap-6 xl:grid-cols-2"><Panel /><Panel lines={5} /></div>
  </div>;
  return <div className="flex min-w-0 flex-col gap-6">
    <div className="space-y-3"><Line width="w-48" height="h-7" /><MetricCards count={tab === "fielding" ? 6 : 5} /><Panel lines={tab === "fielding" ? 5 : 3} /></div>
    {tab === "fielding" && <Panel lines={7} />}
    <Panel lines={3} />
    <div className="grid min-w-0 gap-6 xl:grid-cols-2"><Panel lines={5} /><Panel lines={5} /></div>
  </div>;
}

export default function PlayerProfileLoading({ tab = "overview", bodyOnly = false, label }) {
  const content = <div aria-hidden="true" className="flex min-w-0 flex-col gap-6 sm:gap-8">
    {!bodyOnly && <>
      <div className="flex flex-wrap items-center justify-between gap-3"><Line width="w-36" height="h-11" /><Line width="w-48" height="h-6" /></div>
      <div className="flex flex-col gap-5 rounded-lg border border-border-subtle bg-surface p-4 sm:p-6 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex items-center gap-4"><div className={`${pulse} h-16 w-16 shrink-0 rounded-full sm:h-20 sm:w-20`} /><div className="space-y-3"><Line width="w-36" height="h-3" /><Line width="w-48" height="h-8" /><Line width="w-28" height="h-3" /></div></div>
        <div className="space-y-3"><Line width="w-56" height="h-11" /><div className="flex gap-2"><Line width="w-20" height="h-6" /><Line width="w-20" height="h-6" /></div></div>
      </div>
      <div className="flex min-w-0 gap-3 overflow-hidden border-b border-border-subtle pb-2">{Array.from({ length: 7 }, (_, index) => <Line key={index} width="w-24 shrink-0" height="h-9" />)}</div>
    </>}
    <TabLoading tab={tab} />
  </div>;
  return <div role="status" aria-busy="true" aria-live="polite" className="min-w-0" data-testid="player-profile-loading" data-loading-tab={tab}><span className="sr-only">{label ?? (bodyOnly ? `Loading ${tab} overview...` : "Loading player profile...")}</span>{content}</div>;
}
