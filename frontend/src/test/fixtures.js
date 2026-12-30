export function createDeferred() {
  let resolve;
  let reject;
  const promise = new Promise((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

export function createAxiosError(status, detail = "Error") {
  const err = new Error(`Request failed with status code ${status}`);
  err.isAxiosError = true;
  err.response = {
    status,
    data: { detail },
  };
  return err;
}

export function createNetworkError() {
  const err = new Error("Network Error");
  err.isAxiosError = true;
  return err;
}

export function createCancelError() {
  const err = new Error("canceled");
  err.code = "ERR_CANCELED";
  err.name = "CanceledError";
  err.isAxiosError = true;
  return err;
}

export const DASHBOARD_FIXTURE = {
  matches: 1243,
  players: 809,
  teams: 15,
  venues: 42,
  deliveries: 295732,
  wickets: 14655,
};

export const TOP_BATTERS_FIXTURE = [
  {
    player_id: "ba607b88",
    batter: "V Kohli",
    runs: 9336,
    balls_faced: 6926,
    fours: 844,
    sixes: 316,
    strike_rate: 134.8,
  },
  {
    player_id: "00000002",
    batter: "Zero Runs Batter",
    runs: 0,
    balls_faced: 0,
    fours: 0,
    sixes: 0,
    strike_rate: null,
  },
];

export const TOP_BOWLERS_FIXTURE = [
  {
    player_id: "bw000001",
    bowler: "YS Chahal",
    wickets: 233,
    matches: 184,
  },
  {
    player_id: "bw000002",
    bowler: "B Kumar",
    wickets: 0,
    matches: 1,
  },
];

export const ORANGE_CAP_FIXTURE = [
  { player_id: "ba607b88", batter: "V Kohli", runs: 9336 },
  { player_id: "00000002", batter: "Zero Batter", runs: 0 },
];

export const PURPLE_CAP_FIXTURE = [
  { player_id: "bw000001", bowler: "YS Chahal", wickets: 233 },
  { player_id: "bw000002", bowler: "Zero Bowler", wickets: 0 },
];

export const TOP_TEAMS_FIXTURE = [
  { team: "Mumbai Indians", wins: 157 },
  { team: "Pune Warriors", wins: 12 },
  { team: "Zero Wins XI", wins: 0 },
];

export const PLAYERS_LIST_FIXTURE = [
  { player_id: "ba607b88", player_name: "V Kohli" },
  { player_id: "rg000001", player_name: "RG Sharma" },
];

export const MATCHES_LIST_FIXTURE = [
  {
    match_id: 335982,
    team_1: "Royal Challengers Bangalore",
    team_2: "Kolkata Knight Riders",
    venue: "M Chinnaswamy Stadium",
    city: "Bangalore",
    season: "2007/08",
    toss_winner: "Royal Challengers Bangalore",
    toss_decision: "field",
    match_winner: "Kolkata Knight Riders",
  },
  {
    match_id: 829813,
    team_1: "Royal Challengers Bangalore",
    team_2: "Delhi Daredevils",
    venue: null,
    city: null,
    season: "2015",
    toss_winner: null,
    toss_decision: null,
    match_winner: null,
  },
];

export const TEAMS_LIST_FIXTURE = [
  { team_id: 1, team_name: "Royal Challengers Bengaluru" },
  { team_id: 2, team_name: "Delhi Capitals" },
  { team_id: 3, team_name: "Punjab Kings" },
  { team_id: 4, team_name: "Pune Warriors" },
  { team_id: 5, team_name: "Kochi Tuskers Kerala" },
];

export const PLAYER_CAREER_FIXTURE = {
  player_id: "ba607b88",
  player_name: "V Kohli",
  matches: 282,
  innings: 274,
  not_outs: 44,
  runs: 9336,
  balls_faced: 6926,
  highest_score: 113,
  average: 40.42,
  strike_rate: 134.8,
  hundreds: 9,
  fifties: 68,
  thirties: 58,
  ducks: 12,
  fours: 844,
  sixes: 316,
  dot_balls: 2258,
  singles: 2982,
  doubles: 502,
  triples: 21,
  boundary_percentage: 16.75,
  balls_per_boundary: 5.97,
};

export const RECENT_INNINGS_FIXTURE = [
  {
    season: "2026",
    opponent: "Gujarat Titans",
    runs: 75,
    balls_faced: 42,
    strike_rate: 178.57,
    out: false,
  },
  {
    season: "2026",
    opponent: "Mumbai Indians",
    runs: 0,
    balls_faced: 1,
    strike_rate: 0,
    out: true,
  },
  {
    season: "2025",
    opponent: "Chennai Super Kings",
    runs: 12,
    balls_faced: 10,
    strike_rate: null,
    out: null,
  },
];

export const CAREER_PROGRESSION_FIXTURE = [
  { match_id: 1, season: "2007/08", runs: 1 },
  { match_id: 2, season: "2007/08", runs: null },
  { match_id: 3, season: "2007/08", runs: 23 },
];

export const OPPONENTS_FIXTURE = [
  { opponent: "Punjab Kings", innings: 37, runs: 1217, average: 36.88, strike_rate: 133.59 },
];

export const SEASON_STATS_FIXTURE = [
  {
    season: "2026",
    innings: 16,
    runs: 675,
    highest_score: 105,
    average: 56.25,
    strike_rate: 165.85,
    hundreds: 1,
    fifties: 5,
  },
];

export const VENUE_STATS_FIXTURE = [
  {
    venue: "M Chinnaswamy Stadium",
    innings: 96,
    runs: 3448,
    highest_score: 113,
    average: 41.05,
    strike_rate: 145.06,
  },
];

export const TEAM_PROFILE_FIXTURE = {
  team_name: "Royal Challengers Bengaluru",
  matches: 286,
  wins: 145,
  win_percentage: 51.24,
  no_results: 3,
  highest_score: 263,
  lowest_score: 2,
};

export const TEAM_BATTERS_FIXTURE = [
  { player_id: "ba607b88", batter: "V Kohli", runs: 9336 },
];

export const TEAM_BOWLERS_FIXTURE = [
  { player_id: "bw000001", bowler: "YS Chahal", wickets: 139 },
];

export const TEAM_RECENT_FORM_FIXTURE = [
  { season: "2026", opponent: "Mumbai Indians", result: "W" },
  { season: "2026", opponent: "Kolkata Knight Riders", result: "NR" },
  { season: "2026", opponent: "Chennai Super Kings", result: "L" },
];

export const PLAYER_COMPARISON_FIXTURE = [
  {
    player_id: "ba607b88",
    player_name: "V Kohli",
    runs: 9336,
    balls_faced: 6926,
    fours: 844,
    sixes: 316,
    strike_rate: 134.8,
  },
  {
    player_id: "rg000001",
    player_name: "RG Sharma",
    runs: 0,
    balls_faced: 0,
    fours: 0,
    sixes: 0,
    strike_rate: null,
  },
];

export const TEAM_COMPARISON_FIXTURE = {
  matches: 36,
  team1_wins: 17,
  team2_wins: 19,
};

export const SCORECARD_SUPER_OVER_FIXTURE = {
  match: {
    match_id: 1082625,
    team_1: "Gujarat Lions",
    team_2: "Mumbai Indians",
    venue: "Saurashtra Cricket Association Stadium",
    city: "Rajkot",
    season: "2017",
    toss_winner: "Gujarat Lions",
    toss_decision: "bat",
    match_winner: "Mumbai Indians",
    match_date: "2017-04-29",
  },
  innings: [
    {
      batting_team: "Gujarat Lions",
      innings_number: 1,
      runs: 153,
      overs: "20.0",
      wickets: 9,
      super_over: false,
    },
    {
      batting_team: "Mumbai Indians",
      innings_number: 2,
      runs: 153,
      overs: "20.0",
      wickets: 10,
      super_over: false,
    },
    {
      batting_team: "Mumbai Indians",
      innings_number: 3,
      runs: 11,
      overs: "1.0",
      wickets: 2,
      super_over: true,
    },
    {
      batting_team: "Gujarat Lions",
      innings_number: 4,
      runs: 6,
      overs: "1.0",
      wickets: 0,
      super_over: true,
    },
  ],
  batting: [
    { innings_number: 1, player_id: null, batter: "Ishan Kishan", runs: 48, balls: 35 },
    { innings_number: 2, player_id: "rg000001", batter: "RG Sharma", runs: 5, balls: 10 },
    { innings_number: 3, player_id: "rg000001", batter: "RG Sharma", runs: 0, balls: 0 },
    { innings_number: 4, player_id: "bb000001", batter: "BB McCullum", runs: 2, balls: 3 },
  ],
  wickets: [
    {
      innings_number: 1,
      batter_out_id: null,
      batter_out: "Ishan Kishan",
      bowler_id: null,
      bowler: "Harbhajan Singh",
      kind_of_wicket: "caught",
    },
    {
      innings_number: 1,
      batter_out_id: "aj000001",
      batter_out: "AJ Finch",
      bowler_id: "jj000001",
      bowler: "JJ Bumrah",
      kind_of_wicket: "bowled",
    },
    {
      innings_number: 1,
      batter_out_id: "jp000001",
      batter_out: "JP Faulkner",
      bowler_id: "jj000001",
      bowler: "JJ Bumrah",
      kind_of_wicket: "run out",
    },
  ],
};
