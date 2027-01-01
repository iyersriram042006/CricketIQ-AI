import { Suspense, lazy } from "react";
import { BrowserRouter, Route, Routes, useLocation } from "react-router-dom";

import Layout from "./components/Layout";
import RouteErrorBoundary from "./components/RouteErrorBoundary";
import RouteFallback from "./components/RouteFallback";

const Dashboard = lazy(() => import("./pages/Dashboard"));
const Players = lazy(() => import("./pages/Players"));
const PlayerProfile = lazy(() => import("./pages/PlayerProfile"));
const Matches = lazy(() => import("./pages/Matches"));
const MatchScorecard = lazy(() => import("./pages/MatchScorecard"));
const Analytics = lazy(() => import("./pages/Analytics"));
const PlayerComparison = lazy(() => import("./pages/PlayerComparison"));
const Teams = lazy(() => import("./pages/Teams"));
const TeamProfile = lazy(() => import("./pages/TeamProfile"));
const TeamComparison = lazy(() => import("./pages/TeamComparison"));
const NotFound = lazy(() => import("./pages/NotFound"));

function AppRoutes() {
  const { pathname, search } = useLocation();

  return (
    <Layout>
      <RouteErrorBoundary key={pathname}>
        <Suspense fallback={<RouteFallback pathname={pathname} search={search} />}>
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/players" element={<Players />} />
            <Route path="/players/:playerId" element={<PlayerProfile />} />
            <Route path="/matches" element={<Matches />} />
            <Route path="/analytics" element={<Analytics />} />
            <Route path="/matches/:matchId" element={<MatchScorecard />} />
            <Route path="/compare" element={<PlayerComparison />} />
            <Route path="/teams" element={<Teams />} />
            <Route path="/teams/:teamName" element={<TeamProfile />} />
            <Route path="/team-comparison" element={<TeamComparison />} />
            <Route path="*" element={<NotFound />} />
          </Routes>
        </Suspense>
      </RouteErrorBoundary>
    </Layout>
  );
}

function App() {
  return (
    <BrowserRouter>
      <AppRoutes />
    </BrowserRouter>
  );
}

export default App;
