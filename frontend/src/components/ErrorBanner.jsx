import { AlertCircle } from "lucide-react";
import Button from "./ui/Button";

function ErrorBanner({ message, onRetry }) {
  return (
    <div
      role="alert"
      className="flex min-w-0 flex-col gap-3 rounded-lg border border-error bg-error-container p-4 text-on-error-container sm:p-5"
    >
      <div className="flex items-start gap-2.5">
        <AlertCircle size={18} aria-hidden="true" className="mt-0.5 shrink-0" />
        <p className="text-sm font-medium">{message}</p>
      </div>
      {onRetry && (
        <div>
          <Button type="button" variant="primary" size="md" onClick={onRetry}>
            Retry
          </Button>
        </div>
      )}
    </div>
  );
}

export default ErrorBanner;
