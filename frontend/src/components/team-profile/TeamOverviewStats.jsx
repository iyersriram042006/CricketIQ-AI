import { Card, SectionHeader, StatCard } from "../ui";

function TeamOverviewStats({ team }) {
  return (
    <Card as="section" padding="md" className="flex flex-col gap-4">
      <SectionHeader
        title="Overview Statistics"
        description="Direct API franchise totals — losses and ties are not inferred"
      />

      <div className="grid grid-cols-2 gap-3 sm:gap-4 md:grid-cols-3 xl:grid-cols-6">
        <StatCard label="Matches" value={team.matches} format="number" variant="low" />
        <StatCard label="Wins" value={team.wins} format="number" variant="low" />
        <StatCard label="No Results" value={team.no_results} format="number" variant="low" />
        <StatCard
          label="Win %"
          value={team.win_percentage}
          format="stat"
          suffix="%"
          variant="low"
        />
        <StatCard
          label="Highest Score"
          value={team.highest_score}
          format="number"
          variant="low"
        />
        <StatCard
          label="Lowest Score"
          value={team.lowest_score}
          format="number"
          meta="All regular innings recorded"
          variant="low"
        />
      </div>
    </Card>
  );
}

export default TeamOverviewStats;
