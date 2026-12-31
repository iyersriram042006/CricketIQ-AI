import { LoadingSkeleton } from "./ui";

function RouteFallback() {
  return (
    <div className="flex min-w-0 flex-col gap-6" data-testid="route-fallback">
      <LoadingSkeleton variant="card" label="Loading page..." />
      <LoadingSkeleton variant="table" rows={5} label="Loading page content..." />
    </div>
  );
}

export default RouteFallback;
