import { Component } from "react";
import { AlertCircle } from "lucide-react";
import { isChunkLoadError } from "../utils/chunkError";
import { Button, Card } from "./ui";

class RouteErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, isChunkError: false };
    this.handleRetry = this.handleRetry.bind(this);
    this.handleReload = this.handleReload.bind(this);
  }

  static getDerivedStateFromError(error) {
    return {
      hasError: true,
      isChunkError: isChunkLoadError(error),
    };
  }

  handleRetry() {
    this.setState({ hasError: false, isChunkError: false });
    this.props.onRetry?.();
  }

  handleReload() {
    if (typeof window !== "undefined" && typeof window.location?.reload === "function") {
      window.location.reload();
    }
  }

  render() {
    if (!this.state.hasError) {
      return this.props.children;
    }

    const title = this.state.isChunkError
      ? "Unable to load this page"
      : "Something went wrong";
    const description = this.state.isChunkError
      ? "A page module failed to download. Check your connection and retry, or reload the application."
      : "An unexpected error occurred while rendering this page.";

    return (
      <Card
        as="section"
        role="alert"
        padding="lg"
        className="flex flex-col items-start gap-4 border-error/50 bg-error-container text-on-error-container"
      >
        <div className="flex items-start gap-3">
          <AlertCircle size={20} aria-hidden="true" className="mt-0.5 shrink-0" />
          <div className="min-w-0">
            <h1 className="font-display text-xl font-bold">{title}</h1>
            <p className="mt-1 text-sm">{description}</p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button type="button" variant="secondary" size="md" onClick={this.handleRetry}>
            Try again
          </Button>
          {this.state.isChunkError && (
            <Button type="button" variant="primary" size="md" onClick={this.handleReload}>
              Reload page
            </Button>
          )}
        </div>
      </Card>
    );
  }
}

export default RouteErrorBoundary;
