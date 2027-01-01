import {
  CAREER_PROGRESSION_FIXTURE,
  DASHBOARD_FIXTURE,
  MATCHES_LIST_FIXTURE,
  OPPONENTS_FIXTURE,
  ORANGE_CAP_FIXTURE,
  PLAYERS_LIST_FIXTURE,
  PLAYER_CAREER_FIXTURE,
  PLAYER_COMPARISON_FIXTURE,
  PURPLE_CAP_FIXTURE,
  RECENT_INNINGS_FIXTURE,
  SCORECARD_SUPER_OVER_FIXTURE,
  SEASON_STATS_FIXTURE,
  TEAMS_LIST_FIXTURE,
  TEAM_BATTERS_FIXTURE,
  TEAM_BOWLERS_FIXTURE,
  TEAM_COMPARISON_FIXTURE,
  TEAM_PROFILE_FIXTURE,
  TEAM_RECENT_FORM_FIXTURE,
  TOP_BATTERS_FIXTURE,
  TOP_BOWLERS_FIXTURE,
  TOP_TEAMS_FIXTURE,
  VENUE_STATS_FIXTURE,
} from "../../../src/test/fixtures.js";
import { BATTING_OVERVIEW_FIXTURE, battingDetailFixture } from "../../../src/test/battingFixtures.js";
import { BOWLING_ANALYTICS_OVERVIEW_FIXTURE, bowlingDetailFixture } from "../../../src/test/bowlingFixtures.js";
import { FIELDING_ANALYTICS_OVERVIEW_FIXTURE, fieldingDetailFixture } from "../../../src/test/fieldingFixtures.js";
import { advancedFixture } from "../../../src/test/advancedFixtures.js";
import { formDetailFixture } from "../../../src/test/formFixtures.js";

export const MOCK_API_ORIGIN = "http://127.0.0.1:8000";
export const APP_ORIGIN = "http://127.0.0.1:4173";

export const REGULAR_SCORECARD_FIXTURE = {
  match: {
    match_id: 335982,
    team_1: "Royal Challengers Bangalore",
    team_2: "Kolkata Knight Riders",
    venue: "M Chinnaswamy Stadium",
    city: "Bangalore",
    season: "2007/08",
    toss_winner: "Royal Challengers Bangalore",
    toss_decision: "field",
    match_winner: "Kolkata Knight Riders",
    match_date: "2008-04-18",
  },
  innings: [
    {
      batting_team: "Kolkata Knight Riders",
      innings_number: 1,
      runs: 222,
      overs: "20.0",
      wickets: 3,
      super_over: false,
    },
    {
      batting_team: "Royal Challengers Bangalore",
      innings_number: 2,
      runs: 82,
      overs: "15.1",
      wickets: 10,
      super_over: false,
    },
  ],
  batting: [
    { innings_number: 1, player_id: "bb000001", batter: "BB McCullum", runs: 158, balls: 73 },
    { innings_number: 2, player_id: "p0000001", batter: "P Kumar", runs: 18, balls: 15 },
  ],
  wickets: [
    {
      innings_number: 1,
      batter_out_id: "sc000001",
      batter_out: "SC Ganguly",
      bowler_id: "z0000001",
      bowler: "Z Khan",
      kind_of_wicket: "caught",
    },
  ],
};

function makePlayersPool() {
  const pool = [...PLAYERS_LIST_FIXTURE];
  for (let i = 3; i <= 60; i += 1) {
    pool.push({
      player_id: `p${String(i).padStart(7, "0")}`,
      player_name: `Player ${String(i).padStart(2, "0")}`,
    });
  }
  return pool;
}

function makeMatchesPool() {
  const pool = [...MATCHES_LIST_FIXTURE];
  for (let i = 3; i <= 60; i += 1) {
    pool.push({
      match_id: 400000 + i,
      team_1: "Chennai Super Kings",
      team_2: "Mumbai Indians",
      venue: i % 5 === 0 ? null : "Wankhede Stadium",
      city: "Mumbai",
      season: "2024",
      toss_winner: "Mumbai Indians",
      toss_decision: "bowl",
      match_winner: i % 2 === 0 ? "Mumbai Indians" : "Chennai Super Kings",
    });
  }
  return pool;
}

const PLAYERS_POOL = makePlayersPool();
const MATCHES_POOL = makeMatchesPool();

function corsHeaders(extra = {}) {
  return {
    "Access-Control-Allow-Origin": APP_ORIGIN,
    "Access-Control-Allow-Credentials": "true",
    "Access-Control-Allow-Methods": "GET,OPTIONS",
    "Access-Control-Allow-Headers": "*",
    "Access-Control-Expose-Headers": "X-Total-Count",
    "Content-Type": "application/json",
    ...extra,
  };
}

export async function installMockApi(page, { handler = null, allowConsoleErrors = false } = {}) {
  const requests = [];
  const unexpectedRequests = [];
  const consoleErrors = [];
  const consoleWarnings = [];
  const pageErrors = [];
  const failedRequests = [];

  page.on("pageerror", (err) => {
    pageErrors.push(err.message);
  });

  page.on("console", (msg) => {
    const type = msg.type();
    if (type === "error") consoleErrors.push(msg.text());
    if (type === "warning") consoleWarnings.push(msg.text());
  });

  page.on("requestfailed", (req) => {
    const url = req.url();
    if (!url.startsWith(MOCK_API_ORIGIN) && !url.startsWith(APP_ORIGIN)) {
      unexpectedRequests.push(`FAILED EXTERNAL: ${url}`);
    }
    failedRequests.push(`${req.method()} ${url} (${req.failure()?.errorText ?? "failed"})`);
  });

  await page.route("**/*", async (route) => {
    const req = route.request();
    const url = new URL(req.url());

    // Allow static local Vite preview assets only
    if (url.origin === APP_ORIGIN) {
      await route.continue();
      return;
    }

    // Reject any unexpected origin (especially production Render backend)
    if (url.origin !== MOCK_API_ORIGIN) {
      unexpectedRequests.push(`${req.method()} ${req.url()}`);
      await route.abort("blockedbyclient");
      return;
    }

    if (req.method() === "OPTIONS") {
      await route.fulfill({ status: 204, headers: corsHeaders() });
      return;
    }

    const record = {
      method: req.method(),
      path: url.pathname,
      searchParams: Object.fromEntries(url.searchParams.entries()),
      rawUrl: req.url(),
    };
    requests.push(record);

    if (handler) {
      const custom = await handler(record, route, corsHeaders);
      if (custom === true) return;
      if (custom && typeof custom === "object") {
        await route.fulfill({
          status: custom.status ?? 200,
          headers: corsHeaders(custom.headers),
          body: JSON.stringify(custom.body),
        });
        return;
      }
    }

    const fulfill = (body, extraHeaders = {}, status = 200) =>
      route.fulfill({
        status,
        headers: corsHeaders(extraHeaders),
        body: JSON.stringify(body),
      });

    const { pathname, searchParams } = url;

    const battingDetail = battingDetailFixture(pathname);
    if (battingDetail) return fulfill(battingDetail.data, battingDetail.headers);
    const bowlingDetail = bowlingDetailFixture(pathname);
    if (bowlingDetail) return fulfill(bowlingDetail.data, bowlingDetail.headers);
    const fieldingDetail = fieldingDetailFixture(pathname);
    if (fieldingDetail) return fulfill(fieldingDetail.data, fieldingDetail.headers);
    const advanced = advancedFixture(pathname);
    if (advanced) return fulfill(advanced.data, advanced.headers);
    const formDetail = formDetailFixture(pathname);
    if (formDetail) return fulfill(formDetail.data);

    if (pathname === "/analytics/dashboard") return fulfill(DASHBOARD_FIXTURE);
    if (pathname === "/analytics/top-batters") {
      const limit = Number(searchParams.get("limit") || "10");
      return fulfill(TOP_BATTERS_FIXTURE.slice(0, limit));
    }
    if (pathname === "/analytics/top-bowlers") return fulfill(TOP_BOWLERS_FIXTURE);
    if (pathname === "/analytics/top-teams") return fulfill(TOP_TEAMS_FIXTURE);
    if (pathname === "/analytics/orange-cap") return fulfill(ORANGE_CAP_FIXTURE);
    if (pathname === "/analytics/purple-cap") return fulfill(PURPLE_CAP_FIXTURE);

    if (pathname === "/players") {
      const q = searchParams.get("q");
      const sort = searchParams.get("sort") || "asc";
      const skip = Number(searchParams.get("skip") || "0");
      const limit = Number(searchParams.get("limit") || "50");

      let filtered = [...PLAYERS_POOL];
      if (q !== null) {
        const needle = q.toLowerCase();
        filtered = filtered.filter((p) => p.player_name.toLowerCase().includes(needle));
      }
      filtered.sort((a, b) =>
        sort === "desc"
          ? b.player_name.localeCompare(a.player_name)
          : a.player_name.localeCompare(b.player_name),
      );
      const slice = filtered.slice(skip, skip + limit);
      return fulfill(slice, { "X-Total-Count": String(filtered.length) });
    }

    if (pathname === "/players/search") {
      const q = (searchParams.get("q") || "").toLowerCase();
      const matches = [
        { player_id: "ba607b88", player_name: "V Kohli" },
        { player_id: "rg000001", player_name: "RG Sharma" },
        { player_id: "ms000001", player_name: "MS Dhoni" },
      ].filter((p) => p.player_name.toLowerCase().includes(q));
      return fulfill(matches);
    }

    if (pathname === "/players/ba607b88/batting/overview") return fulfill(BATTING_OVERVIEW_FIXTURE);
    if (pathname === "/players/ba607b88/bowling/overview") return fulfill(BOWLING_ANALYTICS_OVERVIEW_FIXTURE);
    if (pathname === "/players/ba607b88/fielding/overview") return fulfill(FIELDING_ANALYTICS_OVERVIEW_FIXTURE);
    if (pathname === "/players/ba607b88/career") return fulfill(PLAYER_CAREER_FIXTURE);
    if (pathname === "/players/ba607b88/recent-innings") return fulfill(RECENT_INNINGS_FIXTURE);
    if (pathname === "/players/ba607b88/career-progression") {
      return fulfill(CAREER_PROGRESSION_FIXTURE);
    }
    if (pathname === "/players/ba607b88/opponents") return fulfill(OPPONENTS_FIXTURE);
    if (pathname === "/players/ba607b88/season-stats") return fulfill(SEASON_STATS_FIXTURE);
    if (pathname === "/players/ba607b88/venues") return fulfill(VENUE_STATS_FIXTURE);

    if (pathname === "/player-comparison") {
      const p1 = searchParams.get("player1");
      const p2 = searchParams.get("player2");
      const catalog = {
        ba607b88: PLAYER_COMPARISON_FIXTURE[0],
        rg000001: PLAYER_COMPARISON_FIXTURE[1],
        ms000001: {
          player_id: "ms000001",
          player_name: "MS Dhoni",
          runs: 5439,
          balls_faced: 3957,
          fours: 375,
          sixes: 264,
          strike_rate: 137.45,
        },
      };
      const out = [catalog[p1], catalog[p2]].filter(Boolean);
      return fulfill(out);
    }

    if (pathname === "/teams") return fulfill(TEAMS_LIST_FIXTURE);
    if (pathname === "/teams/search") {
      const q = (searchParams.get("q") || "").toLowerCase();
      return fulfill(
        [
          { team_name: "Royal Challengers Bengaluru" },
          { team_name: "Mumbai Indians" },
          { team_name: "Chennai Super Kings" },
        ].filter((t) => t.team_name.toLowerCase().includes(q)),
      );
    }
    if (pathname === "/teams/compare") return fulfill(TEAM_COMPARISON_FIXTURE);

    const encodedRcb = `/teams/${encodeURIComponent("Royal Challengers Bengaluru")}`;
    if (pathname === encodedRcb) return fulfill(TEAM_PROFILE_FIXTURE);
    if (pathname === `${encodedRcb}/stats`) return fulfill(TEAM_BATTERS_FIXTURE);
    if (pathname === `${encodedRcb}/bowlers`) return fulfill(TEAM_BOWLERS_FIXTURE);
    if (pathname === `${encodedRcb}/recent-form`) return fulfill(TEAM_RECENT_FORM_FIXTURE);

    if (pathname === "/matches") {
      const q = searchParams.get("q");
      const skip = Number(searchParams.get("skip") || "0");
      const limit = Number(searchParams.get("limit") || "50");

      let filtered = [...MATCHES_POOL];
      if (q !== null) {
        const needle = q.toLowerCase();
        filtered = filtered.filter(
          (m) =>
            m.team_1.toLowerCase().includes(needle) ||
            m.team_2.toLowerCase().includes(needle) ||
            (m.venue || "").toLowerCase().includes(needle) ||
            (m.season || "").toLowerCase().includes(needle),
        );
      }
      const slice = filtered.slice(skip, skip + limit);
      return fulfill(slice, { "X-Total-Count": String(filtered.length) });
    }

    if (pathname === "/matches/1082625/scorecard") {
      return fulfill(SCORECARD_SUPER_OVER_FIXTURE);
    }
    if (pathname === "/matches/335982/scorecard") {
      return fulfill(REGULAR_SCORECARD_FIXTURE);
    }

    unexpectedRequests.push(`${req.method()} ${req.url()}`);
    await fulfill({ detail: `Unmocked API route: ${pathname}` }, {}, 501);
  });

  return {
    requests,
    unexpectedRequests,
    consoleErrors,
    consoleWarnings,
    pageErrors,
    failedRequests,
    assertClean() {
      if (unexpectedRequests.length > 0) {
        throw new Error(`Unexpected requests: ${unexpectedRequests.join("; ")}`);
      }
      if (pageErrors.length > 0) {
        throw new Error(`Uncaught page errors: ${pageErrors.join("; ")}`);
      }
      if (!allowConsoleErrors && consoleErrors.length > 0) {
        throw new Error(`Console errors: ${consoleErrors.join("; ")}`);
      }
      if (!allowConsoleErrors && failedRequests.length > 0) {
        throw new Error(`Failed requests: ${failedRequests.join("; ")}`);
      }
    },
  };
}
