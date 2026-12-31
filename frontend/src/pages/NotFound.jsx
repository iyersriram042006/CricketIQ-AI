import { Compass } from "lucide-react";
import { Link } from "react-router-dom";
import { Card, EmptyState, PageHeader } from "../components/ui";

function NotFound() {
  return (
    <div className="flex min-w-0 flex-col gap-6">
      <Card as="section" padding="lg">
        <PageHeader
          eyebrow="Route Error"
          title="Page not found"
          description="The page you requested does not exist or may have been moved."
        />
      </Card>

      <EmptyState
        icon={Compass}
        title="We could not find that view."
        description="Return to the Dashboard or browse Players, Teams, and Matches from the navigation bar."
        action={
          <Link
            to="/"
            className="inline-flex min-h-11 items-center rounded-control bg-primary px-4 py-2 text-sm font-semibold text-on-primary transition-colors duration-[var(--ciq-duration-state)] hover:bg-primary-container hover:text-on-primary-container"
          >
            Back to Dashboard
          </Link>
        }
      />
    </div>
  );
}

export default NotFound;
