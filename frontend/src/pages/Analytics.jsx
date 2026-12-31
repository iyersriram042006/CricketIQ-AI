import TopBattersTable from "../components/TopBattersTable";
import TopBowlersTable from "../components/TopBowlersTable";
import TopTeamsTable from "../components/TopTeamsTable";
import TopBattersChart from "../components/TopBattersChart";
import OrangeCapTable from "../components/OrangeCapTable";
import PurpleCapTable from "../components/PurpleCapTable";
import { Badge, Card, PageHeader } from "../components/ui";

function Analytics() {
  return (
    <div className="flex min-w-0 flex-col gap-6 sm:gap-8">
      <Card as="section" padding="lg">
        <PageHeader
          eyebrow="Historical Dataset Intelligence"
          title="IPL Analytics"
          description="Explore all-time cumulative batting, bowling, cap, and franchise win leaderboards powered directly by recorded match statistics."
          actions={<Badge variant="primary">All-Time Records</Badge>}
        />
      </Card>

      <TopBattersChart />

      <div className="grid min-w-0 grid-cols-1 gap-6 xl:grid-cols-2">
        <TopBattersTable />
        <TopBowlersTable />
      </div>

      <div className="grid min-w-0 grid-cols-1 gap-6 xl:grid-cols-2">
        <OrangeCapTable />
        <PurpleCapTable />
      </div>

      <TopTeamsTable />
    </div>
  );
}

export default Analytics;
