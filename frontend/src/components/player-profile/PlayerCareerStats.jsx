import { Card, SectionHeader, StatCard } from "../ui";

function PlayerCareerStats({ career }) {
  return (
    <div className="flex min-w-0 flex-col gap-6">
      <Card as="section" padding="md" className="flex flex-col gap-4">
        <SectionHeader
          title="Career Batting Statistics"
          description="Cumulative all-time IPL batting totals"
        />
        <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
          <StatCard label="Matches" value={career.matches} format="number" variant="low" />
          <StatCard label="Innings" value={career.innings} format="number" variant="low" />
          <StatCard label="Not Outs" value={career.not_outs} format="number" variant="low" />
          <StatCard label="Runs" value={career.runs} format="number" variant="low" />
          <StatCard label="Balls Faced" value={career.balls_faced} format="number" variant="low" />
          <StatCard label="Highest Score" value={career.highest_score} format="number" variant="low" />
          <StatCard label="Average" value={career.average} format="stat" variant="low" />
          <StatCard label="Strike Rate" value={career.strike_rate} format="stat" variant="low" />
        </div>
      </Card>

      <div className="grid gap-6 xl:grid-cols-2">
        <Card
          as="section"
          data-testid="career-milestones-section"
          padding="md"
          className="flex flex-col gap-4"
        >
          <SectionHeader
            title="Career Milestones"
            description="Scoring landmarks and dismissals"
          />
          <div className="grid grid-cols-2 gap-3 sm:gap-4">
            <StatCard label="Hundreds" value={career.hundreds} format="number" variant="low" />
            <StatCard label="Fifties" value={career.fifties} format="number" variant="low" />
            <StatCard label="Scores 30–49" value={career.thirties} format="number" variant="low" />
            <StatCard label="Ducks" value={career.ducks} format="number" variant="low" />
          </div>
        </Card>

        <Card
          as="section"
          data-testid="batting-breakdown-section"
          padding="md"
          className="flex flex-col gap-4"
        >
          <SectionHeader
            title="Batting Breakdown"
            description="Scoring shots and boundary efficiency"
          />
          <div className="grid grid-cols-2 gap-3 sm:gap-4 md:grid-cols-4">
            <StatCard label="Fours" value={career.fours} format="number" variant="low" />
            <StatCard label="Sixes" value={career.sixes} format="number" variant="low" />
            <StatCard label="Dot Balls" value={career.dot_balls} format="number" variant="low" />
            <StatCard label="Singles" value={career.singles} format="number" variant="low" />
            <StatCard label="Doubles" value={career.doubles} format="number" variant="low" />
            <StatCard label="Triples" value={career.triples} format="number" variant="low" />
            <StatCard label="Boundary %" value={career.boundary_percentage} format="stat" suffix="%" variant="low" />
            <StatCard label="Balls / Boundary" value={career.balls_per_boundary} format="stat" variant="low" />
          </div>
        </Card>
      </div>
    </div>
  );
}

export default PlayerCareerStats;
