function ErrorBanner({ message, onRetry }) {
  return (
    <div className="rounded-xl border border-red-700 bg-red-950/60 p-4 text-red-200 sm:p-6">
      <p className={onRetry ? "mb-4" : ""}>{message}</p>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="rounded-lg bg-blue-600 px-4 py-2 font-semibold text-white hover:bg-blue-700"
        >
          Retry
        </button>
      )}
    </div>
  );
}

export default ErrorBanner;
