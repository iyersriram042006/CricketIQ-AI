import { useEffect, useRef, useState } from "react";
import { ArrowLeftRight, Users } from "lucide-react";

import api from "../services/api";
import PlayerSearch from "../components/PlayerSearch";
import ErrorBanner from "../components/ErrorBanner";
import PlayerComparisonResults from "../components/comparison/PlayerComparisonResults";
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
  isObjectArray,
} from "../utils/errors";

const EMPTY_SLOT = { value: "", label: "" };

function PlayerComparison() {
  const [slot1, setSlot1] = useState(EMPTY_SLOT);
  const [slot2, setSlot2] = useState(EMPTY_SLOT);
  const [display1, setDisplay1] = useState(null);
  const [display2, setDisplay2] = useState(null);

  const [players, setPlayers] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [hasSearched, setHasSearched] = useState(false);

  const controllerRef = useRef(null);
  const lastRequestRef = useRef(null);
  const swapNonceRef = useRef(0);

  useEffect(() => {
    return () => {
      controllerRef.current?.abort();
    };
  }, []);

  const runComparison = (params) => {
    lastRequestRef.current = params;

    controllerRef.current?.abort();
    const controller = new AbortController();
    controllerRef.current = controller;

    setLoading(true);
    setError(null);
    setPlayers([]);
    setHasSearched(true);

    api
      .get("/player-comparison", {
        params,
        signal: controller.signal,
      })
      .then((res) => {
        if (controllerRef.current !== controller) return;
        if (!isObjectArray(res.data)) {
          setPlayers([]);
          setError("Unable to load data. Please try again.");
          return;
        }
        setPlayers(res.data);
      })
      .catch((err) => {
        if (controllerRef.current !== controller || isCanceledError(err)) return;
        setPlayers([]);
        setError(getApiErrorMessage(err, "Player"));
      })
      .finally(() => {
        if (controllerRef.current === controller) {
          setLoading(false);
        }
      });
  };

  const comparePlayers = () => {
    if (!slot1.value || !slot2.value) return;
    runComparison({ player1: slot1.value, player2: slot2.value });
  };

  const retryComparison = () => {
    if (!lastRequestRef.current) return;
    runComparison(lastRequestRef.current);
  };

  const swapPlayers = () => {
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
          eyebrow="Head-to-Head Statistical Workspace"
          title="Player Comparison"
          description="Select two batters to compare cumulative IPL batting totals side by side in exact API order."
          actions={<Badge variant="primary">All-Time Batting</Badge>}
        />
      </Card>

      <Card as="section" padding="md" className="flex flex-col gap-4">
        <div className="grid grid-cols-1 items-end gap-3 md:grid-cols-[1fr_auto_1fr_auto]">
          <div className="flex min-w-0 flex-col gap-1.5">
            <span className="text-xs font-semibold uppercase tracking-wider text-on-surface-variant">
              Player 1
            </span>
            <PlayerSearch
              label="Search player 1"
              onSelectItem={(item) => setSlot1(item ?? EMPTY_SLOT)}
              externalDisplay={display1}
            />
          </div>

          <div className="flex justify-center md:pb-0.5">
            <IconButton
              label="Swap players"
              variant="surface"
              onClick={swapPlayers}
              disabled={!canSwap}
            >
              <ArrowLeftRight size={16} aria-hidden="true" />
            </IconButton>
          </div>

          <div className="flex min-w-0 flex-col gap-1.5">
            <span className="text-xs font-semibold uppercase tracking-wider text-on-surface-variant">
              Player 2
            </span>
            <PlayerSearch
              label="Search player 2"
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
            onClick={comparePlayers}
            className="w-full md:w-auto md:min-w-[132px]"
          >
            {loading ? "Comparing..." : "Compare"}
          </Button>
        </div>
      </Card>

      {loading && (
        <div className="flex flex-col gap-6">
          <LoadingSkeleton variant="card" label="Loading comparison..." />
          <LoadingSkeleton variant="table" rows={2} label="Loading batting metrics..." />
        </div>
      )}

      {!loading && error && (
        <ErrorBanner
          message={error}
          onRetry={retryComparison}
        />
      )}

      {!loading && !error && !hasSearched && (
        <EmptyState
          icon={Users}
          title="Select two players to compare."
          description="Search and pick Player 1 and Player 2 above, then click Compare."
        />
      )}

      {!loading && !error && hasSearched && players.length === 0 && (
        <EmptyState
          icon={Users}
          title="No comparison data found."
        />
      )}

      {!loading && !error && players.length > 0 && (
        <PlayerComparisonResults players={players} />
      )}
    </div>
  );
}

export default PlayerComparison;
