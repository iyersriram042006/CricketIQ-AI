-- Schema only, taken from cricketiq_backup_2026_08_04.sql (no data, no owners).

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

SET default_tablespace = '';

SET default_table_access_method = heap;

CREATE TABLE public.deliveries (
    delivery_id bigint NOT NULL,
    match_id integer NOT NULL,
    innings_number smallint NOT NULL,
    batting_team text NOT NULL,
    over_number smallint NOT NULL,
    ball_number smallint NOT NULL,
    batter text NOT NULL,
    non_striker text NOT NULL,
    bowler text NOT NULL,
    batter_runs smallint DEFAULT 0 NOT NULL,
    extras_runs smallint DEFAULT 0 NOT NULL,
    total_runs smallint DEFAULT 0 NOT NULL,
    wides smallint DEFAULT 0 NOT NULL
);

CREATE SEQUENCE public.deliveries_delivery_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.deliveries_delivery_id_seq OWNED BY public.deliveries.delivery_id;

CREATE TABLE public.extras_breakdown (
    extra_id integer NOT NULL,
    match_id integer NOT NULL,
    innings_number smallint NOT NULL,
    over_number smallint NOT NULL,
    ball_number smallint NOT NULL,
    extra_type text NOT NULL,
    extra_runs smallint NOT NULL,
    CONSTRAINT extras_breakdown_type_check CHECK ((extra_type = ANY (ARRAY['wides'::text, 'noballs'::text, 'byes'::text, 'legbyes'::text, 'penalty'::text])))
);

CREATE SEQUENCE public.extras_breakdown_extra_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.extras_breakdown_extra_id_seq OWNED BY public.extras_breakdown.extra_id;

CREATE TABLE public.match_squads (
    match_id integer,
    team_name text NOT NULL,
    player_id text,
    player_name text NOT NULL
);

CREATE TABLE public.matches (
    match_id integer NOT NULL,
    team_1 text NOT NULL,
    team_2 text NOT NULL,
    venue text,
    city text,
    season text,
    toss_winner text,
    toss_decision text,
    match_winner text,
    CONSTRAINT matches_toss_decision_check CHECK ((toss_decision = ANY (ARRAY['bat'::text, 'field'::text])))
);

CREATE TABLE public.player_career_stats (
    player_id text NOT NULL,
    player_name text,
    matches integer,
    innings integer,
    not_outs integer,
    runs integer,
    balls_faced integer,
    highest_score integer,
    average numeric(6,2),
    strike_rate numeric(6,2),
    hundreds integer,
    fifties integer,
    thirties integer,
    ducks integer,
    fours integer,
    sixes integer,
    dot_balls integer,
    singles integer,
    doubles integer,
    triples integer,
    boundary_percentage numeric(6,2),
    balls_per_boundary numeric(6,2),
    runs_per_match numeric(6,2),
    runs_per_innings numeric(6,2),
    last_updated timestamp without time zone DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE public.player_match_stats (
    match_id integer NOT NULL,
    player_id character varying(20) NOT NULL,
    player_name text,
    season text,
    venue text,
    opponent text,
    runs integer,
    balls_faced integer,
    fours integer,
    sixes integer,
    "out" boolean,
    dismissal_type text,
    strike_rate numeric(6,2),
    dot_balls integer,
    singles integer,
    doubles integer,
    triples integer
);

CREATE TABLE public.player_of_match (
    match_id integer,
    player_id text,
    player_name text NOT NULL
);

CREATE MATERIALIZED VIEW public.player_stats AS
 SELECT batter,
    sum(batter_runs) AS runs,
    count(*) FILTER (WHERE (wides = 0)) AS balls_faced,
    count(*) FILTER (WHERE (batter_runs = 4)) AS fours,
    count(*) FILTER (WHERE (batter_runs = 6)) AS sixes,
    round(((100.0 * (sum(batter_runs))::numeric) / (NULLIF(count(*) FILTER (WHERE (wides = 0)), 0))::numeric), 2) AS strike_rate
   FROM public.deliveries
  GROUP BY batter
  WITH NO DATA;

CREATE TABLE public.players (
    player_id text NOT NULL,
    player_name text NOT NULL
);

CREATE TABLE public.powerplays (
    powerplay_id integer NOT NULL,
    match_id integer NOT NULL,
    innings_number smallint NOT NULL,
    from_over numeric(3,1) NOT NULL,
    to_over numeric(3,1) NOT NULL,
    powerplay_type text NOT NULL
);

CREATE SEQUENCE public.powerplays_powerplay_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.powerplays_powerplay_id_seq OWNED BY public.powerplays.powerplay_id;

CREATE TABLE public.team_aliases (
    original_name character varying(100) NOT NULL,
    canonical_name character varying(100) NOT NULL
);

CREATE TABLE public.teams (
    team_id integer NOT NULL,
    team_name text NOT NULL
);

CREATE TABLE public.venue_aliases (
    original_name character varying(200) NOT NULL,
    canonical_name character varying(200) NOT NULL
);

CREATE TABLE public.venues (
    venue_id integer NOT NULL,
    venue_name text NOT NULL,
    city text
);

CREATE TABLE public.wickets (
    wicket_id integer NOT NULL,
    match_id integer NOT NULL,
    innings_number smallint NOT NULL,
    batting_team text NOT NULL,
    over_number smallint NOT NULL,
    ball_number smallint NOT NULL,
    batter_out text NOT NULL,
    bowler text NOT NULL,
    fielder text,
    kind_of_wicket text NOT NULL,
    CONSTRAINT wickets_kind_of_wicket_check CHECK ((kind_of_wicket = ANY (ARRAY['caught'::text, 'bowled'::text, 'lbw'::text, 'run out'::text, 'stumped'::text, 'hit wicket'::text, 'retired hurt'::text, 'retired out'::text, 'obstructing the field'::text, 'caught and bowled'::text, 'hit the ball twice'::text, 'timed out'::text])))
);

CREATE SEQUENCE public.wickets_wicket_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.wickets_wicket_id_seq OWNED BY public.wickets.wicket_id;

ALTER TABLE ONLY public.deliveries ALTER COLUMN delivery_id SET DEFAULT nextval('public.deliveries_delivery_id_seq'::regclass);

ALTER TABLE ONLY public.extras_breakdown ALTER COLUMN extra_id SET DEFAULT nextval('public.extras_breakdown_extra_id_seq'::regclass);

ALTER TABLE ONLY public.powerplays ALTER COLUMN powerplay_id SET DEFAULT nextval('public.powerplays_powerplay_id_seq'::regclass);

ALTER TABLE ONLY public.wickets ALTER COLUMN wicket_id SET DEFAULT nextval('public.wickets_wicket_id_seq'::regclass);

ALTER TABLE ONLY public.deliveries
    ADD CONSTRAINT deliveries_pkey PRIMARY KEY (delivery_id);

ALTER TABLE ONLY public.extras_breakdown
    ADD CONSTRAINT extras_breakdown_pkey PRIMARY KEY (extra_id);

ALTER TABLE ONLY public.matches
    ADD CONSTRAINT matches_pkey PRIMARY KEY (match_id);

ALTER TABLE ONLY public.player_career_stats
    ADD CONSTRAINT player_career_stats_pkey PRIMARY KEY (player_id);

ALTER TABLE ONLY public.player_match_stats
    ADD CONSTRAINT player_match_stats_pkey PRIMARY KEY (match_id, player_id);

ALTER TABLE ONLY public.players
    ADD CONSTRAINT players_pkey PRIMARY KEY (player_id);

ALTER TABLE ONLY public.powerplays
    ADD CONSTRAINT powerplays_pkey PRIMARY KEY (powerplay_id);

ALTER TABLE ONLY public.team_aliases
    ADD CONSTRAINT team_aliases_pkey PRIMARY KEY (original_name);

ALTER TABLE ONLY public.teams
    ADD CONSTRAINT teams_pkey PRIMARY KEY (team_id);

ALTER TABLE ONLY public.teams
    ADD CONSTRAINT teams_team_name_key UNIQUE (team_name);

ALTER TABLE ONLY public.venue_aliases
    ADD CONSTRAINT venue_aliases_pkey PRIMARY KEY (original_name);

ALTER TABLE ONLY public.venues
    ADD CONSTRAINT venues_pkey PRIMARY KEY (venue_id);

ALTER TABLE ONLY public.venues
    ADD CONSTRAINT venues_venue_name_key UNIQUE (venue_name);

ALTER TABLE ONLY public.wickets
    ADD CONSTRAINT wickets_pkey PRIMARY KEY (wicket_id);

CREATE INDEX idx_deliveries_batter ON public.deliveries USING btree (batter);

CREATE INDEX idx_deliveries_bowler ON public.deliveries USING btree (bowler);

CREATE INDEX idx_deliveries_match_id ON public.deliveries USING btree (match_id);

CREATE INDEX idx_wickets_batter_out ON public.wickets USING btree (batter_out);

CREATE INDEX idx_wickets_match_id ON public.wickets USING btree (match_id);

ALTER TABLE ONLY public.deliveries
    ADD CONSTRAINT deliveries_match_id_fkey FOREIGN KEY (match_id) REFERENCES public.matches(match_id);

ALTER TABLE ONLY public.extras_breakdown
    ADD CONSTRAINT extras_breakdown_match_id_fkey FOREIGN KEY (match_id) REFERENCES public.matches(match_id);

ALTER TABLE ONLY public.match_squads
    ADD CONSTRAINT match_squads_match_id_fkey FOREIGN KEY (match_id) REFERENCES public.matches(match_id);

ALTER TABLE ONLY public.match_squads
    ADD CONSTRAINT match_squads_player_id_fkey FOREIGN KEY (player_id) REFERENCES public.players(player_id);

ALTER TABLE ONLY public.player_of_match
    ADD CONSTRAINT player_of_match_match_id_fkey FOREIGN KEY (match_id) REFERENCES public.matches(match_id);

ALTER TABLE ONLY public.player_of_match
    ADD CONSTRAINT player_of_match_player_id_fkey FOREIGN KEY (player_id) REFERENCES public.players(player_id);

ALTER TABLE ONLY public.powerplays
    ADD CONSTRAINT powerplays_match_id_fkey FOREIGN KEY (match_id) REFERENCES public.matches(match_id);

ALTER TABLE ONLY public.wickets
    ADD CONSTRAINT wickets_match_id_fkey FOREIGN KEY (match_id) REFERENCES public.matches(match_id);
