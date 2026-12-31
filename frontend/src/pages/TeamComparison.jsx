import { useEffect, useRef, useState } from "react";
import { ArrowLeftRight, Shield } from "lucide-react";

import api from "../services/api";
import TeamSearch from "../components/TeamSearch";
import ErrorBanner from "../components/ErrorBanner";
import TeamComparisonResults from "../components/comparison/TeamComparisonResults";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  IconButton,
  LoadingSkeleton,
  PageHeader,
} from "../components/ui";
import {
  getApiErrorMessage,
  isCanceledError,
  isPlainObject,
} from "../utils/errors";

const EMPTY_SLOT = { value: "", label: "" };

function TeamComparison() {
  const [slot1, setSlot1] = useState(EMPTY_SLOT);
  const [slot2, setSlot2] = useState(EMPTY_SLOT);
  const [display1, setDisplay1] = useState(null);
  const [display2, setDisplay2] = useState(null);
  const [comparedTeams, setComparedTeams] = useState(null);
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const controllerRef = useRef(null);
  const lastRequestRef = useRef(null);
  const swapNonceRef = useRef(0);

  useEffect(() => {
    return () => {
      controllerRef.current?.abort();
    };
  }, []);

  const runComparison = (selected) => {
    lastRequestRef.current = selected;

    controllerRef.current?.abort();
    const controller = new AbortController();
    controllerRef.current = controller;

    setLoading(true);
    setError(null);
    setResult(null);
    setComparedTeams(null);

    api
      .get("/teams/compare", {
        params: selected,
        signal: controller.signal,
      })
      .then((res) => {
        if (controllerRef.current !== controller) return;
        if (!isPlainObject(res.data)) {
          setResult(null);
          setComparedTeams(null);
          setError("Unable to load data. Please try again.");
          return;
        }
        setResult(res.data);
        setComparedTeams(selected);
      })
      .catch((err) => {
        if (controllerRef.current !== controller || isCanceledError(err)) return;
        setResult(null);
        setComparedTeams(null);
        setError(getApiErrorMessage(err, "Team"));
      })
      .finally(() => {
        if (controllerRef.current === controller) {
          setLoading(false);
        }
      });
  };

  const compareTeams = () => {
    if (!slot1.value || !slot2.value) return;
    runComparison({ team1: slot1.value, team2: slot2.value });
  };

  const retryComparison = () => {
    if (!lastRequestRef.current) return;
    runComparison(lastRequestRef.current);
  };

  const swapTeams = () => {
    swapNonceRef.current += 1;
    const nonce = swapNonceRef.current;
    const next1 = slot2;
    const next2 = slot1;
    setSlot1(next1);
    setSlot2(next2);
    setDisplay1({ text: next1.label, nonce });
    setDisplay2({ text: next2.label, nonce });
  };

  const canCompare = Boolean(slot1.value && slot2.value) && !loading;
  const canSwap = Boolean(slot1.value || slot2.value || slot1.label || slot2.label);

  return (
    <div className="flex min-w-0 flex-col gap-6 sm:gap-8">
      <Card as="section" padding="lg">
        <PageHeader
          eyebrow="Head-to-Head Franchise Intelligence"
          title="Team Comparison"
          description="Select two canonical franchises to compare direct IPL head-to-head encounters and wins."
          actions={<Badge variant="primary">Direct Head-to-Head</Badge>}
        />
      </Card>

      <Card as="section" padding="md" className="flex flex-col gap-4">
        <div className="grid grid-cols-1 items-end gap-3 md:grid-cols-[1fr_auto_1fr_auto]">
          <div className="flex min-w-0 flex-col gap-1.5">
            <span className="text-xs font-semibold uppercase tracking-wider text-on-surface-variant">
              Team 1
            </span>
            <TeamSearch
              label="Search team 1"
              onSelectItem={(item) => setSlot1(item ?? EMPTY_SLOT)}
              externalDisplay={display1}
            />
          </div>

          <div className="flex justify-center md:pb-0.5">
            <IconButton
              label="Swap teams"
              variant="surface"
              onClick={swapTeams}
              disabled={!canSwap}
            >
              <ArrowLeftRight size={16} aria-hidden="true" />
            </IconButton>
          </div>

          <div className="flex min-w-0 flex-col gap-1.5">
            <span className="text-xs font-semibold uppercase tracking-wider text-on-surface-variant">
              Team 2
            </span>
            <TeamSearch
              label="Search team 2"
              onSelectItem={(item) => setSlot2(item ?? EMPTY_SLOT)}
              externalDisplay={display2}
            />
          </div>

          <Button
            type="button"
            variant="primary"
            size="md"
            loading={loading}
            disabled={!canCompare}
            onClick={compareTeams}
            className="w-full md:w-auto md:min-w-[132px]"
          >
            {loading ? "Comparing..." : "Compare"}
          </Button>
        </div>
      </Card>

      {loading && (
        <div className="flex flex-col gap-6">
          <LoadingSkeleton variant="card" label="Loading comparison..." />
          <LoadingSkeleton variant="block" label="Loading head-to-head statistics..." className="h-44" />
        </div>
      )}

      {!loading && error && (
        <ErrorBanner
          message={error}
          onRetry={retryComparison}
        />
      )}

      {!loading && !error && !result && (
        <EmptyState
          icon={Shield}
          title="Select two teams to compare."
          description="Search and pick Team 1 and Team 2 above, then click Compare."
        />
      )}

      {!loading && !error && result && comparedTeams && (
        <TeamComparisonResults comparedTeams={comparedTeams} result={result} />
      )}
    </div>
  );
}

export default TeamComparison;
