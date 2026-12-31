import { useEffect, useState } from "react";
import { ArrowLeft } from "lucide-react";
import { Link, useParams } from "react-router-dom";

import api from "../services/api";
import ErrorBanner from "../components/ErrorBanner";
import InningsScorecardCard from "../components/match-scorecard/InningsScorecardCard";
import InningsSummaryStrip from "../components/match-scorecard/InningsSummaryStrip";
import MatchScorecardHeader from "../components/match-scorecard/MatchScorecardHeader";
import { EmptyState, LoadingSkeleton } from "../components/ui";
import {
  getApiErrorMessage,
  isCanceledError,
  isObjectArray,
  isPlainObject,
} from "../utils/errors";

function BackToMatchesLink() {
  return (
    <div>
      <Link
        to="/matches"
        className="inline-flex min-h-11 items-center gap-1.5 rounded-full border border-border-subtle bg-surface px-3.5 py-1.5 text-xs font-semibold text-on-surface transition-colors duration-[var(--ciq-duration-state)] hover:bg-surface-low sm:min-h-9"
      >
        <ArrowLeft size={14} aria-hidden="true" />
        <span>Back to Matches</span>
      </Link>
    </div>
  );
}

function MatchScorecard() {
  const { matchId } = useParams();
  const encodedMatchId = encodeURIComponent(String(matchId ?? ""));

  const [scorecard, setScorecard] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;

    setScorecard(null);
    setLoading(true);
    setError(null);

    api
      .get(`/matches/${encodedMatchId}/scorecard`, { signal: controller.signal })
      .then((res) => {
        if (!active) return;
        if (
          !isPlainObject(res.data) ||
          !isPlainObject(res.data.match) ||
          !isObjectArray(res.data.innings) ||
          !isObjectArray(res.data.batting) ||
          !isObjectArray(res.data.wickets)
        ) {
          setError("Unable to load data. Please try again.");
          return;
        }
        setScorecard(res.data);
      })
      .catch((err) => {
        if (!active || isCanceledError(err)) return;
        setError(getApiErrorMessage(err, "Match"));
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [encodedMatchId, reloadKey]);

  if (loading) {
    return (
      <div className="flex min-w-0 flex-col gap-6">
        <LoadingSkeleton variant="card" label="Loading match scorecard..." />
        <LoadingSkeleton variant="table" rows={5} label="Loading innings details..." />
      </div>
    );
  }

  if (error) {
    return (
      <div className="flex min-w-0 flex-col gap-6">
        <BackToMatchesLink />
        <h1 className="font-display text-3xl font-extrabold tracking-tight text-on-surface sm:text-4xl">
          Match Scorecard
        </h1>
        <ErrorBanner
          message={error}
          onRetry={() => setReloadKey((prev) => prev + 1)}
        />
      </div>
    );
  }

  if (!scorecard) {
    return (
      <div className="flex min-w-0 flex-col gap-6">
        <BackToMatchesLink />
        <h1 className="font-display text-3xl font-extrabold tracking-tight text-on-surface sm:text-4xl">
          Match Scorecard
        </h1>
        <EmptyState
          title="Match not found."
          action={
            <Link
              to="/matches"
              className="inline-flex min-h-11 items-center rounded-control bg-primary px-4 py-2 text-sm font-semibold text-on-primary hover:bg-primary-container"
            >
              Back to Matches
            </Link>
          }
        />
      </div>
    );
  }

  const hasSuperOver = scorecard.innings.some((inning) => inning.super_over === true);

  return (
    <div className="flex min-w-0 flex-col gap-6 sm:gap-8">
      <MatchScorecardHeader match={scorecard.match} hasSuperOver={hasSuperOver} />

      <InningsSummaryStrip innings={scorecard.innings} />

      {scorecard.innings.length === 0 && (
        <EmptyState title="No innings data available for this match." />
      )}

      {scorecard.innings.map((inning) => {
        const inningBatting = scorecard.batting.filter(
          (player) => player.innings_number === inning.innings_number,
        );
        const inningWickets = scorecard.wickets.filter(
          (wicket) => wicket.innings_number === inning.innings_number,
        );

        return (
          <InningsScorecardCard
            key={inning.innings_number}
            inning={inning}
            batting={inningBatting}
            wickets={inningWickets}
          />
        );
      })}
    </div>
  );
}

export default MatchScorecard;
