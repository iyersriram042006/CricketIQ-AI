import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
} from "recharts";
import api from "../services/api";
import ErrorBanner from "../components/ErrorBanner";
import {
  formatStat,
  getApiErrorMessage,
  isCanceledError,
  isObjectArray,
  isPlainObject,
} from "../utils/errors";

const INITIAL_SECTION = { data: [], loading: true, error: null };

function PlayerProfile() {
  const { playerId } = useParams();

  const [career, setCareer] = useState(null);
  const [careerLoading, setCareerLoading] = useState(true);
  const [careerError, setCareerError] = useState(null);
  const [careerReload, setCareerReload] = useState(0);

  const [recentInnings, setRecentInnings] = useState(INITIAL_SECTION);
  const [recentReload, setRecentReload] = useState(0);

  const [progression, setProgression] = useState(INITIAL_SECTION);
  const [progressionReload, setProgressionReload] = useState(0);

  const [opponents, setOpponents] = useState(INITIAL_SECTION);
  const [opponentsReload, setOpponentsReload] = useState(0);

  const [seasonStats, setSeasonStats] = useState(INITIAL_SECTION);
  const [seasonReload, setSeasonReload] = useState(0);

  const [venues, setVenues] = useState(INITIAL_SECTION);
  const [venuesReload, setVenuesReload] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;

    setCareer(null);
    setCareerLoading(true);
    setCareerError(null);

    api
      .get(`/players/${playerId}/career`, { signal: controller.signal })
      .then((res) => {
        if (!active) return;
        if (!isPlainObject(res.data)) {
          setCareerError("Unable to load data. Please try again.");
          return;
        }
        setCareer(res.data);
      })
      .catch((err) => {
        if (!active || isCanceledError(err)) return;
        setCareerError(getApiErrorMessage(err, "Player"));
      })
      .finally(() => {
        if (active) setCareerLoading(false);
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [playerId, careerReload]);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;

    setRecentInnings(INITIAL_SECTION);

    api
      .get(`/players/${playerId}/recent-innings`, { signal: controller.signal })
      .then((res) => {
        if (!active) return;
        if (!isObjectArray(res.data)) {
          setRecentInnings({ data: [], loading: false, error: "Unable to load data. Please try again." });
          return;
        }
        setRecentInnings({ data: res.data, loading: false, error: null });
      })
      .catch((err) => {
        if (!active || isCanceledError(err)) return;
        setRecentInnings({ data: [], loading: false, error: getApiErrorMessage(err, "Recent innings") });
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [playerId, recentReload]);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;

    setProgression(INITIAL_SECTION);

    api
      .get(`/players/${playerId}/career-progression`, { signal: controller.signal })
      .then((res) => {
        if (!active) return;
        if (!isObjectArray(res.data)) {
          setProgression({ data: [], loading: false, error: "Unable to load data. Please try again." });
          return;
        }

        let cumulativeRuns = 0;
        const chartData = [];

        res.data.forEach((match, index) => {
          if (typeof match?.runs === "number" && Number.isFinite(match.runs)) {
            cumulativeRuns += match.runs;
            chartData.push({
              match: index + 1,
              season: match.season,
              runs: cumulativeRuns,
            });
          }
        });

        setProgression({ data: chartData, loading: false, error: null });
      })
      .catch((err) => {
        if (!active || isCanceledError(err)) return;
        setProgression({ data: [], loading: false, error: getApiErrorMessage(err, "Career progression") });
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [playerId, progressionReload]);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;

    setOpponents(INITIAL_SECTION);

    api
      .get(`/players/${playerId}/opponents`, { signal: controller.signal })
      .then((res) => {
        if (!active) return;
        if (!isObjectArray(res.data)) {
          setOpponents({ data: [], loading: false, error: "Unable to load data. Please try again." });
          return;
        }
        setOpponents({ data: res.data, loading: false, error: null });
      })
      .catch((err) => {
        if (!active || isCanceledError(err)) return;
        setOpponents({ data: [], loading: false, error: getApiErrorMessage(err, "Opponent statistics") });
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [playerId, opponentsReload]);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;

    setSeasonStats(INITIAL_SECTION);

    api
      .get(`/players/${playerId}/season-stats`, { signal: controller.signal })
      .then((res) => {
        if (!active) return;
        if (!isObjectArray(res.data)) {
          setSeasonStats({ data: [], loading: false, error: "Unable to load data. Please try again." });
          return;
        }
        setSeasonStats({ data: res.data, loading: false, error: null });
      })
      .catch((err) => {
        if (!active || isCanceledError(err)) return;
        setSeasonStats({ data: [], loading: false, error: getApiErrorMessage(err, "Season statistics") });
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [playerId, seasonReload]);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;

    setVenues(INITIAL_SECTION);

    api
      .get(`/players/${playerId}/venues`, { signal: controller.signal })
      .then((res) => {
        if (!active) return;
        if (!isObjectArray(res.data)) {
          setVenues({ data: [], loading: false, error: "Unable to load data. Please try again." });
          return;
        }
        setVenues({ data: res.data, loading: false, error: null });
      })
      .catch((err) => {
        if (!active || isCanceledError(err)) return;
        setVenues({ data: [], loading: false, error: getApiErrorMessage(err, "Venue statistics") });
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [playerId, venuesReload]);

  if (careerLoading) {
    return (
      <div className="text-2xl text-white">
        Loading...
      </div>
    );
  }

  if (careerError) {
    return (
      <div className="text-white">
        <h1 className="mb-8 text-5xl font-bold">Player Profile</h1>
        <ErrorBanner
          message={careerError}
          onRetry={() => setCareerReload((prev) => prev + 1)}
        />
      </div>
    );
  }

  if (!career) {
    return (
      <div className="text-2xl text-white">
        Player not found.
      </div>
    );
  }

  return (
    <div className="text-white">

      <h1 className="mb-8 text-5xl font-bold">
        Player Profile
      </h1>

      <div className="rounded-xl bg-slate-800 p-8">

        <h2 className="mb-2 text-3xl font-semibold">
          {career.player_name}
        </h2>

        <p className="mb-8 text-slate-400">
          Player ID: {career.player_id}
        </p>

        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">

          <div className="rounded-lg bg-slate-700 p-4">
            <p className="text-slate-300">
              Matches
            </p>

            <p className="text-3xl font-bold">
              {formatStat(career.matches)}
            </p>
          </div>

          <div className="rounded-lg bg-slate-700 p-4">
            <p className="text-slate-300">
              Runs
            </p>

            <p className="text-3xl font-bold">
              {formatStat(career.runs)}
            </p>
          </div>

          <div className="rounded-lg bg-slate-700 p-4">
            <p className="text-slate-300">
              Highest Score
            </p>

            <p className="text-3xl font-bold">
              {formatStat(career.highest_score)}
            </p>
          </div>

          <div className="rounded-lg bg-slate-700 p-4">
            <p className="text-slate-300">
              Average
            </p>

            <p className="text-3xl font-bold">
              {formatStat(career.average)}
            </p>
          </div>

          <div className="rounded-lg bg-slate-700 p-4">
            <p className="text-slate-300">
              Strike Rate
            </p>

            <p className="text-3xl font-bold">
              {formatStat(career.strike_rate)}
            </p>
          </div>

          <div className="rounded-lg bg-slate-700 p-4">
            <p className="text-slate-300">
              Not Outs
            </p>

            <p className="text-3xl font-bold">
              {formatStat(career.not_outs)}
            </p>
          </div>

        </div>

        <div className="mt-10">

          <h3 className="mb-5 text-2xl font-bold">
            Career Milestones
          </h3>

          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">

            <div className="rounded-lg bg-slate-700 p-4">
              <p className="text-slate-300">
                💯 Hundreds
              </p>

              <p className="text-3xl font-bold">
                {formatStat(career.hundreds)}
              </p>
            </div>

            <div className="rounded-lg bg-slate-700 p-4">
              <p className="text-slate-300">
                🏏 Fifties
              </p>

              <p className="text-3xl font-bold">
                {formatStat(career.fifties)}
              </p>
            </div>

            <div className="rounded-lg bg-slate-700 p-4">
              <p className="text-slate-300">
                🔥 Scores 30–49
              </p>

              <p className="text-3xl font-bold">
                {formatStat(career.thirties)}
              </p>
            </div>

            <div className="rounded-lg bg-slate-700 p-4">
              <p className="text-slate-300">
                ❌ Ducks
              </p>

              <p className="text-3xl font-bold">
                {formatStat(career.ducks)}
              </p>
            </div>

            <div className="rounded-lg bg-slate-700 p-4">
              <p className="text-slate-300">
                4️⃣ Fours
              </p>

              <p className="text-3xl font-bold">
                {formatStat(career.fours)}
              </p>
            </div>

            <div className="rounded-lg bg-slate-700 p-4">
              <p className="text-slate-300">
                6️⃣ Sixes
              </p>

              <p className="text-3xl font-bold">
                {formatStat(career.sixes)}
              </p>
            </div>
            <div className="mt-10">

  <h3 className="mb-5 text-2xl font-bold">
    Batting Breakdown
  </h3>

  <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">

    <div className="rounded-lg bg-slate-700 p-4">
      <p className="text-slate-300">🎯 Dot Balls</p>
      <p className="text-3xl font-bold">
        {formatStat(career.dot_balls)}
      </p>
    </div>

    <div className="rounded-lg bg-slate-700 p-4">
      <p className="text-slate-300">1️⃣ Singles</p>
      <p className="text-3xl font-bold">
        {formatStat(career.singles)}
      </p>
    </div>

    <div className="rounded-lg bg-slate-700 p-4">
      <p className="text-slate-300">2️⃣ Doubles</p>
      <p className="text-3xl font-bold">
        {formatStat(career.doubles)}
      </p>
    </div>

    <div className="rounded-lg bg-slate-700 p-4">
      <p className="text-slate-300">3️⃣ Triples</p>
      <p className="text-3xl font-bold">
        {formatStat(career.triples)}
      </p>
    </div>

    <div className="rounded-lg bg-slate-700 p-4">
      <p className="text-slate-300">📈 Boundary %</p>
      <p className="text-3xl font-bold">
        {formatStat(career.boundary_percentage, "%")}
      </p>
    </div>

    <div className="rounded-lg bg-slate-700 p-4">
      <p className="text-slate-300">⚡ Balls / Boundary</p>
      <p className="text-3xl font-bold">
        {formatStat(career.balls_per_boundary)}
      </p>
    </div>

  </div>

</div>

          </div>

        </div>

        <div className="mt-10">

          <h3 className="mb-5 text-2xl font-bold">
            Career Runs Progression
          </h3>

          {progression.loading && (
            <div className="rounded-xl bg-slate-700 p-6 text-slate-300">
              Loading career progression...
            </div>
          )}

          {!progression.loading && progression.error && (
            <ErrorBanner
              message={progression.error}
              onRetry={() => setProgressionReload((prev) => prev + 1)}
            />
          )}

          {!progression.loading && !progression.error && progression.data.length === 0 && (
            <div className="rounded-xl bg-slate-700 p-6 text-slate-300">
              No career progression data available.
            </div>
          )}

          {!progression.loading && !progression.error && progression.data.length > 0 && (
            <div className="rounded-xl bg-slate-700 p-6">

              <ResponsiveContainer
                width="100%"
                height={350}
              >

                <LineChart data={progression.data}>

                  <CartesianGrid strokeDasharray="3 3" />

                  <XAxis
                    dataKey="match"
                    tickCount={8}
                  />

                  <YAxis
                    domain={[0, "dataMax + 500"]}
                  />

                  <Tooltip
                    formatter={(value) => [`${value} Runs`, "Career Runs"]}
                    labelFormatter={(value) => `Match ${value}`}
                  />

                  <Line
                    type="natural"
                    dataKey="runs"
                    stroke="#3b82f6"
                    strokeWidth={3}
                    dot={false}
                  />

                </LineChart>

              </ResponsiveContainer>

            </div>
          )}

        </div>

        <div className="mt-10">

          <h3 className="mb-5 text-2xl font-bold">
            Recent Innings
          </h3>

          {recentInnings.loading && (
            <div className="rounded-lg bg-slate-700 p-6 text-slate-300">
              Loading recent innings...
            </div>
          )}

          {!recentInnings.loading && recentInnings.error && (
            <ErrorBanner
              message={recentInnings.error}
              onRetry={() => setRecentReload((prev) => prev + 1)}
            />
          )}

          {!recentInnings.loading && !recentInnings.error && recentInnings.data.length === 0 && (
            <div className="rounded-lg bg-slate-700 p-6 text-slate-300">
              No recent innings available.
            </div>
          )}

          {!recentInnings.loading && !recentInnings.error && recentInnings.data.length > 0 && (
            <div className="overflow-x-auto rounded-lg">

              <table className="w-full">

                <thead>

                  <tr className="border-b border-slate-700">

                    <th className="py-3 text-left">
                      Season
                    </th>

                    <th className="text-left">
                      Opponent
                    </th>

                    <th className="text-right">
                      Runs
                    </th>

                    <th className="text-right">
                      Balls
                    </th>

                    <th className="text-right">
                      Strike Rate
                    </th>

                    <th className="text-center">
                      Status
                    </th>

                  </tr>

                </thead>

                <tbody>

                  {recentInnings.data.map((inning, index) => (

                    <tr
                      key={index}
                      className="border-b border-slate-700 hover:bg-slate-700/30"
                    >

                      <td className="py-3">
                        {formatStat(inning.season)}
                      </td>

                      <td>
                        {formatStat(inning.opponent)}
                      </td>

                      <td className="text-right font-semibold">
                        {typeof inning.runs === "number" && Number.isFinite(inning.runs)
                          ? `${inning.runs}${inning.out === false ? "*" : ""}`
                          : "–"}
                      </td>

                      <td className="text-right">
                        {formatStat(inning.balls_faced)}
                      </td>

                      <td className="text-right">
                        {formatStat(inning.strike_rate)}
                      </td>

                      <td className="text-center">

                        {inning.out === true ? (
                          <span className="text-red-400">
                            Out
                          </span>
                        ) : inning.out === false ? (
                          <span className="font-semibold text-green-400">
                            Not Out
                          </span>
                        ) : (
                          <span className="text-slate-400">
                            –
                          </span>
                        )}

                      </td>

                    </tr>

                  ))}

                </tbody>

              </table>

            </div>
          )}

        </div>
        <div className="mt-10">

        <h3 className="mb-5 text-2xl font-bold">
          Opponent Statistics
        </h3>

        {opponents.loading && (
          <div className="rounded-lg bg-slate-700 p-6 text-slate-300">
            Loading opponent statistics...
          </div>
        )}

        {!opponents.loading && opponents.error && (
          <ErrorBanner
            message={opponents.error}
            onRetry={() => setOpponentsReload((prev) => prev + 1)}
          />
        )}

        {!opponents.loading && !opponents.error && opponents.data.length === 0 && (
          <div className="rounded-lg bg-slate-700 p-6 text-slate-300">
            No opponent statistics available.
          </div>
        )}

        {!opponents.loading && !opponents.error && opponents.data.length > 0 && (
          <div className="overflow-x-auto rounded-lg">

            <table className="w-full">

              <thead>

                <tr className="border-b border-slate-700">

                  <th className="py-3 text-left">
                    Opponent
                  </th>

                  <th className="text-right">
                    Innings
                  </th>

                  <th className="text-right">
                    Runs
                  </th>

                  <th className="text-right">
                    Average
                  </th>

                  <th className="text-right">
                    Strike Rate
                  </th>

                </tr>

              </thead>

              <tbody>

                {opponents.data.map((team, index) => (

                  <tr
                    key={`${team.opponent ?? "unknown"}-${index}`}
                    className="border-b border-slate-700 hover:bg-slate-700/30"
                  >

                    <td className="py-3">
                      {formatStat(team.opponent)}
                    </td>

                    <td className="text-right">
                      {formatStat(team.innings)}
                    </td>

                    <td className="text-right font-semibold">
                      {formatStat(team.runs)}
                    </td>

                    <td className="text-right">
                      {formatStat(team.average)}
                    </td>

                    <td className="text-right">
                      {formatStat(team.strike_rate)}
                    </td>

                  </tr>

                ))}

        </tbody>

      </table>

    </div>
        )}

</div>
<div className="mt-10">

  <h3 className="mb-5 text-2xl font-bold">
    Season-wise Performance
  </h3>

  {seasonStats.loading && (
    <div className="rounded-lg bg-slate-700 p-6 text-slate-300">
      Loading season statistics...
    </div>
  )}

  {!seasonStats.loading && seasonStats.error && (
    <ErrorBanner
      message={seasonStats.error}
      onRetry={() => setSeasonReload((prev) => prev + 1)}
    />
  )}

  {!seasonStats.loading && !seasonStats.error && seasonStats.data.length === 0 && (
    <div className="rounded-lg bg-slate-700 p-6 text-slate-300">
      No season statistics available.
    </div>
  )}

  {!seasonStats.loading && !seasonStats.error && seasonStats.data.length > 0 && (
    <div className="overflow-x-auto rounded-lg">

      <table className="w-full">

        <thead>

          <tr className="border-b border-slate-700">

            <th className="py-3 text-left">Season</th>
            <th className="text-right">Innings</th>
            <th className="text-right">Runs</th>
            <th className="text-right">HS</th>
            <th className="text-right">Avg</th>
            <th className="text-right">SR</th>
            <th className="text-right">100s</th>
            <th className="text-right">50s</th>

          </tr>

        </thead>

        <tbody>

          {seasonStats.data.map((season, index) => (

            <tr
              key={`${season.season ?? "unknown"}-${index}`}
              className="border-b border-slate-700 hover:bg-slate-700/30"
            >

              <td className="py-3 font-semibold">
                {formatStat(season.season)}
              </td>

              <td className="text-right">
                {formatStat(season.innings)}
              </td>

              <td className="text-right font-bold">
                {formatStat(season.runs)}
              </td>

              <td className="text-right">
                {formatStat(season.highest_score)}
              </td>

              <td className="text-right">
                {formatStat(season.average)}
              </td>

              <td className="text-right">
                {formatStat(season.strike_rate)}
              </td>

              <td className="text-right">
                {formatStat(season.hundreds)}
              </td>

              <td className="text-right">
                {formatStat(season.fifties)}
              </td>

            </tr>

          ))}

        </tbody>

      </table>

    </div>
  )}

</div>
<div className="mt-10">

  <h3 className="mb-5 text-2xl font-bold">
    Venue Statistics
  </h3>

  {venues.loading && (
    <div className="rounded-lg bg-slate-700 p-6 text-slate-300">
      Loading venue statistics...
    </div>
  )}

  {!venues.loading && venues.error && (
    <ErrorBanner
      message={venues.error}
      onRetry={() => setVenuesReload((prev) => prev + 1)}
    />
  )}

  {!venues.loading && !venues.error && venues.data.length === 0 && (
    <div className="rounded-lg bg-slate-700 p-6 text-slate-300">
      No venue statistics available.
    </div>
  )}

  {!venues.loading && !venues.error && venues.data.length > 0 && (
    <div className="overflow-x-auto rounded-lg">

      <table className="w-full">

        <thead>

          <tr className="border-b border-slate-700">

            <th className="py-3 text-left">Venue</th>
            <th className="text-right">Innings</th>
            <th className="text-right">Runs</th>
            <th className="text-right">HS</th>
            <th className="text-right">Avg</th>
            <th className="text-right">SR</th>

          </tr>

        </thead>

        <tbody>

          {venues.data.map((venue, index) => (

            <tr
              key={`${venue.venue ?? "unknown"}-${index}`}
              className="border-b border-slate-700 hover:bg-slate-700/30"
            >

              <td className="py-3">{formatStat(venue.venue)}</td>
              <td className="text-right">{formatStat(venue.innings)}</td>
              <td className="text-right">{formatStat(venue.runs)}</td>
              <td className="text-right">{formatStat(venue.highest_score)}</td>
              <td className="text-right">{formatStat(venue.average)}</td>
              <td className="text-right">{formatStat(venue.strike_rate)}</td>

            </tr>

          ))}

        </tbody>

      </table>

    </div>
  )}

</div>

      </div>

    </div>
  );
}

export default PlayerProfile;