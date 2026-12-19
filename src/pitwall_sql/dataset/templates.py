"""The question templates: phrasings, the SQL they mean, and what they need from the data.

Each template has several phrasings of one question and one SQL query with slots:

- ``{year}``: the season (also part of the race's name in the question);
- ``{race}``: a filter on ``meetings m`` (see :mod:`.forms`), the race as the question names it;
- ``{driver}`` / ``{driver_b}``: filters on a ``session_drivers`` alias (``d``, ``d2``...);
- ``{team}``, ``{lap}``, ``{compound}``, ``{kind}``: plain values.

Every query orders its rows, so a result has one canonical order and digest. Queries
join meetings and sessions and filter ``s.session_name = 'Race'``: the dataset is about
races. Times stay in seconds as stored; the question says "in seconds" where it helps.
"""

from dataclasses import dataclass
from typing import Literal

Needs = Literal[
    "race",
    "race_driver",
    "race_driver_pair",
    "race_team",
    "race_driver_lap",
    "race_lap",
    "race_compound",
    "race_kind",
    "season_driver",
    "season_team",
    "season",
]

RACE = "s.session_name = 'Race' AND m.year = {year} AND {race}"
"""The race filter every race-level query ends with (``s``: sessions, ``m``: meetings)."""


@dataclass(frozen=True)
class Template:
    """A question with its phrasings and its SQL.

    Attributes:
        id: Stable id, e.g. ``results.winner``.
        category: results, grid, pace, pit_stops, tyres, neutralisations, flags, weather, season.
        difficulty: easy (one table and a filter), medium (joins or one aggregate),
            hard (subqueries, comparisons or several aggregates).
        questions: Phrasings with ``{race}``, ``{driver}``... slots.
        sql: The query with slots.
        needs: What one example of it needs from the data.
        unseen: Held out of training and validation entirely: tests whether the model
            composes SQL it was never shown.
    """

    id: str
    category: str
    difficulty: Literal["easy", "medium", "hard"]
    questions: tuple[str, ...]
    sql: str
    needs: Needs
    unseen: bool = False


def _sql(text: str) -> str:
    return " ".join(text.split())


TEMPLATES: tuple[Template, ...] = (
    # --- results -----------------------------------------------------------------------
    Template(
        "results.winner",
        "results",
        "easy",
        (
            "Who won {race}?",
            "Which driver won {race}?",
            "Name the winner of {race}.",
            "Who took victory at {race}, and for which team?",
        ),
        _sql(f"""
            SELECT d.name_acronym, d.full_name, d.team_name
            FROM session_results r
            JOIN sessions s ON s.session_key = r.session_key
            JOIN meetings m ON m.meeting_key = s.meeting_key
            JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number
            WHERE {RACE} AND r.position = 1
        """),
        "race",
    ),
    Template(
        "results.podium",
        "results",
        "easy",
        (
            "Who finished on the podium at {race}?",
            "List the top three finishers of {race} in order.",
            "What was the podium of {race}?",
        ),
        _sql(f"""
            SELECT r.position, d.name_acronym, d.team_name
            FROM session_results r
            JOIN sessions s ON s.session_key = r.session_key
            JOIN meetings m ON m.meeting_key = s.meeting_key
            JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number
            WHERE {RACE} AND r.position <= 3
            ORDER BY r.position
        """),
        "race",
    ),
    Template(
        "results.driver_finish",
        "results",
        "easy",
        (
            "Where did {driver} finish in {race}?",
            "What was {driver}'s finishing position at {race}?",
            "In {race}, which position did {driver} finish in?",
        ),
        _sql(f"""
            SELECT r.position, r.dnf, r.dns, r.dsq
            FROM session_results r
            JOIN sessions s ON s.session_key = r.session_key
            JOIN meetings m ON m.meeting_key = s.meeting_key
            JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number
            WHERE {RACE} AND {{driver}}
        """),
        "race_driver",
    ),
    Template(
        "results.driver_points",
        "results",
        "easy",
        (
            "How many points did {driver} score at {race}?",
            "What did {driver} take away in points from {race}?",
            "Points for {driver} in {race}?",
        ),
        _sql(f"""
            SELECT r.points
            FROM session_results r
            JOIN sessions s ON s.session_key = r.session_key
            JOIN meetings m ON m.meeting_key = s.meeting_key
            JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number
            WHERE {RACE} AND {{driver}}
        """),
        "race_driver",
    ),
    Template(
        "results.retirements",
        "results",
        "easy",
        (
            "Which drivers did not finish {race}?",
            "Who retired from {race}?",
            "List the DNFs at {race}.",
        ),
        _sql(f"""
            SELECT d.name_acronym, r.number_of_laps
            FROM session_results r
            JOIN sessions s ON s.session_key = r.session_key
            JOIN meetings m ON m.meeting_key = s.meeting_key
            JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number
            WHERE {RACE} AND r.dnf
            ORDER BY r.number_of_laps DESC, d.name_acronym
        """),
        "race",
    ),
    Template(
        "results.winning_margin",
        "results",
        "medium",
        (
            "By how many seconds did the winner of {race} beat second place?",
            "What was the winning margin at {race}?",
            "How far behind the winner did the runner-up finish at {race}?",
        ),
        _sql(f"""
            SELECT d.name_acronym, r.gap_to_leader_s
            FROM session_results r
            JOIN sessions s ON s.session_key = r.session_key
            JOIN meetings m ON m.meeting_key = s.meeting_key
            JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number
            WHERE {RACE} AND r.position = 2
        """),
        "race",
    ),
    Template(
        "results.head_to_head",
        "results",
        "hard",
        (
            "Who finished ahead at {race}, {driver} or {driver_b}?",
            "At {race}, did {driver} beat {driver_b}?",
            "Between {driver} and {driver_b}, who had the better result at {race}?",
        ),
        _sql(f"""
            SELECT d.name_acronym, r.position
            FROM session_results r
            JOIN sessions s ON s.session_key = r.session_key
            JOIN meetings m ON m.meeting_key = s.meeting_key
            JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number
            WHERE {RACE} AND ({{driver}} OR {{driver_b}})
            ORDER BY r.position NULLS LAST
        """),
        "race_driver_pair",
    ),
    Template(
        "results.team_points",
        "results",
        "medium",
        (
            "How many points did {team} score at {race}?",
            "What was {team}'s points haul from {race}?",
            "Total points for {team} at {race}?",
        ),
        _sql(f"""
            SELECT SUM(r.points) AS points
            FROM session_results r
            JOIN sessions s ON s.session_key = r.session_key
            JOIN meetings m ON m.meeting_key = s.meeting_key
            JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number
            WHERE {RACE} AND {{team}}
        """),
        "race_team",
    ),
    # --- grid ----------------------------------------------------------------------------
    Template(
        "grid.pole",
        "grid",
        "easy",
        (
            "Who started {race} from pole position?",
            "Who was on pole for {race}?",
            "Which driver started first at {race}?",
        ),
        _sql(f"""
            SELECT d.name_acronym, g.quali_lap_duration
            FROM starting_grid g
            JOIN sessions s ON s.session_key = g.session_key
            JOIN meetings m ON m.meeting_key = s.meeting_key
            JOIN session_drivers d ON d.session_key = g.session_key AND d.driver_number = g.driver_number
            WHERE {RACE} AND g.position = 1
        """),
        "race",
    ),
    Template(
        "grid.driver_grid",
        "grid",
        "easy",
        (
            "Where did {driver} start {race}?",
            "What grid position did {driver} have at {race}?",
            "From which grid slot did {driver} start in {race}?",
        ),
        _sql(f"""
            SELECT g.position
            FROM starting_grid g
            JOIN sessions s ON s.session_key = g.session_key
            JOIN meetings m ON m.meeting_key = s.meeting_key
            JOIN session_drivers d ON d.session_key = g.session_key AND d.driver_number = g.driver_number
            WHERE {RACE} AND {{driver}}
        """),
        "race_driver",
    ),
    Template(
        "grid.positions_gained",
        "grid",
        "medium",
        (
            "How many places did {driver} gain or lose from grid to flag at {race}?",
            "What was {driver}'s net position change at {race}, start to finish?",
        ),
        _sql(f"""
            SELECT g.position AS grid, r.position AS finish, g.position - r.position AS places_gained
            FROM session_results r
            JOIN starting_grid g ON g.session_key = r.session_key AND g.driver_number = r.driver_number
            JOIN sessions s ON s.session_key = r.session_key
            JOIN meetings m ON m.meeting_key = s.meeting_key
            JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number
            WHERE {RACE} AND {{driver}}
        """),
        "race_driver",
        unseen=True,
    ),
    Template(
        "grid.biggest_gainer",
        "grid",
        "hard",
        (
            "Who gained the most places at {race}?",
            "Which driver made up the most positions from the grid at {race}?",
            "Biggest mover from start to finish at {race}?",
        ),
        _sql(f"""
            SELECT d.name_acronym, g.position AS grid, r.position AS finish,
                   g.position - r.position AS places_gained
            FROM session_results r
            JOIN starting_grid g ON g.session_key = r.session_key AND g.driver_number = r.driver_number
            JOIN sessions s ON s.session_key = r.session_key
            JOIN meetings m ON m.meeting_key = s.meeting_key
            JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number
            WHERE {RACE} AND r.position IS NOT NULL
            ORDER BY places_gained DESC, r.position
            LIMIT 1
        """),
        "race",
    ),
    # --- pace ----------------------------------------------------------------------------
    Template(
        "pace.fastest_lap",
        "pace",
        "medium",
        (
            "Who set the fastest lap at {race}, and what was the time?",
            "What was the fastest lap of {race}?",
            "Which driver had the quickest lap in {race}?",
        ),
        _sql(f"""
            SELECT d.name_acronym, l.lap_number, l.lap_duration
            FROM laps l
            JOIN sessions s ON s.session_key = l.session_key
            JOIN meetings m ON m.meeting_key = s.meeting_key
            JOIN session_drivers d ON d.session_key = l.session_key AND d.driver_number = l.driver_number
            WHERE {RACE} AND l.lap_duration IS NOT NULL
            ORDER BY l.lap_duration, l.lap_number
            LIMIT 1
        """),
        "race",
    ),
    Template(
        "pace.driver_best_lap",
        "pace",
        "easy",
        (
            "What was {driver}'s best lap time at {race}?",
            "How fast was {driver}'s quickest lap in {race}, and on which lap?",
            "Best lap for {driver} at {race}?",
        ),
        _sql(f"""
            SELECT l.lap_number, l.lap_duration
            FROM laps l
            JOIN sessions s ON s.session_key = l.session_key
            JOIN meetings m ON m.meeting_key = s.meeting_key
            JOIN session_drivers d ON d.session_key = l.session_key AND d.driver_number = l.driver_number
            WHERE {RACE} AND {{driver}} AND l.lap_duration IS NOT NULL
            ORDER BY l.lap_duration, l.lap_number
            LIMIT 1
        """),
        "race_driver",
    ),
    Template(
        "pace.driver_average",
        "pace",
        "medium",
        (
            "What was {driver}'s average lap time at {race}, leaving out lap 1 and pit laps?",
            "On average, how fast did {driver} lap at {race}, excluding the opening lap and pit laps?",
        ),
        _sql(f"""
            SELECT ROUND(AVG(l.lap_duration), 3) AS average_lap_s, COUNT(*) AS laps
            FROM laps l
            JOIN sessions s ON s.session_key = l.session_key
            JOIN meetings m ON m.meeting_key = s.meeting_key
            JOIN session_drivers d ON d.session_key = l.session_key AND d.driver_number = l.driver_number
            WHERE {RACE} AND {{driver}} AND l.lap_number > 1
              AND NOT l.is_pit_in_lap AND NOT l.is_pit_out_lap AND l.lap_duration IS NOT NULL
        """),
        "race_driver",
    ),
    Template(
        "pace.laps_led",
        "pace",
        "medium",
        (
            "How many laps did {driver} lead at {race}?",
            "For how many laps was {driver} in the lead during {race}?",
            "Laps led by {driver} at {race}?",
        ),
        _sql(f"""
            SELECT COUNT(*) AS laps_led
            FROM laps l
            JOIN sessions s ON s.session_key = l.session_key
            JOIN meetings m ON m.meeting_key = s.meeting_key
            JOIN session_drivers d ON d.session_key = l.session_key AND d.driver_number = l.driver_number
            WHERE {RACE} AND {{driver}} AND l.position = 1
        """),
        "race_driver",
    ),
    Template(
        "pace.position_at_lap",
        "pace",
        "easy",
        (
            "What position was {driver} in after lap {lap} of {race}?",
            "Where was {driver} running at the end of lap {lap} at {race}?",
        ),
        _sql(f"""
            SELECT l.position, l.gap_to_leader_s
            FROM laps l
            JOIN sessions s ON s.session_key = l.session_key
            JOIN meetings m ON m.meeting_key = s.meeting_key
            JOIN session_drivers d ON d.session_key = l.session_key AND d.driver_number = l.driver_number
            WHERE {RACE} AND {{driver}} AND l.lap_number = {{lap}}
        """),
        "race_driver_lap",
    ),
    Template(
        "pace.leader_at_lap",
        "pace",
        "medium",
        (
            "Who was leading {race} at the end of lap {lap}?",
            "Which driver led {race} after lap {lap}?",
        ),
        _sql(f"""
            SELECT d.name_acronym
            FROM laps l
            JOIN sessions s ON s.session_key = l.session_key
            JOIN meetings m ON m.meeting_key = s.meeting_key
            JOIN session_drivers d ON d.session_key = l.session_key AND d.driver_number = l.driver_number
            WHERE {RACE} AND l.lap_number = {{lap}} AND l.position = 1
        """),
        "race_lap",
    ),
    Template(
        "pace.top_speed",
        "pace",
        "medium",
        (
            "What was {driver}'s top speed through the speed trap at {race}?",
            "How fast did {driver} go at the speed trap in {race}, at best?",
        ),
        _sql(f"""
            SELECT MAX(l.st_speed) AS top_speed_kmh
            FROM laps l
            JOIN sessions s ON s.session_key = l.session_key
            JOIN meetings m ON m.meeting_key = s.meeting_key
            JOIN session_drivers d ON d.session_key = l.session_key AND d.driver_number = l.driver_number
            WHERE {RACE} AND {{driver}}
        """),
        "race_driver",
        unseen=True,
    ),
    Template(
        "pace.best_sector",
        "pace",
        "hard",
        (
            "Who was fastest through sector 1 at {race}?",
            "Which driver set the best first-sector time at {race}?",
        ),
        _sql(f"""
            SELECT d.name_acronym, l.lap_number, l.sector_1
            FROM laps l
            JOIN sessions s ON s.session_key = l.session_key
            JOIN meetings m ON m.meeting_key = s.meeting_key
            JOIN session_drivers d ON d.session_key = l.session_key AND d.driver_number = l.driver_number
            WHERE {RACE} AND l.sector_1 IS NOT NULL
            ORDER BY l.sector_1, l.lap_number
            LIMIT 1
        """),
        "race",
    ),
    # --- pit stops -----------------------------------------------------------------------
    Template(
        "pit_stops.driver_count",
        "pit_stops",
        "easy",
        (
            "How many pit stops did {driver} make at {race}?",
            "How often did {driver} pit during {race}?",
            "Number of stops for {driver} at {race}?",
        ),
        _sql(f"""
            SELECT COUNT(*) AS pit_stops
            FROM pit_stops p
            JOIN sessions s ON s.session_key = p.session_key
            JOIN meetings m ON m.meeting_key = s.meeting_key
            JOIN session_drivers d ON d.session_key = p.session_key AND d.driver_number = p.driver_number
            WHERE {RACE} AND {{driver}}
        """),
        "race_driver",
    ),
    Template(
        "pit_stops.driver_laps",
        "pit_stops",
        "easy",
        (
            "On which laps did {driver} pit at {race}?",
            "At {race}, on which laps did {driver} stop?",
        ),
        _sql(f"""
            SELECT p.lap_number, p.lane_duration
            FROM pit_stops p
            JOIN sessions s ON s.session_key = p.session_key
            JOIN meetings m ON m.meeting_key = s.meeting_key
            JOIN session_drivers d ON d.session_key = p.session_key AND d.driver_number = p.driver_number
            WHERE {RACE} AND {{driver}}
            ORDER BY p.lap_number
        """),
        "race_driver",
    ),
    Template(
        "pit_stops.fastest",
        "pit_stops",
        "medium",
        (
            "Who had the fastest pit stop at {race}?",
            "What was the quickest stationary time in the pits at {race}?",
            "Which team turned around the fastest stop at {race}?",
        ),
        _sql(f"""
            SELECT d.name_acronym, d.team_name, p.lap_number, p.stop_duration
            FROM pit_stops p
            JOIN sessions s ON s.session_key = p.session_key
            JOIN meetings m ON m.meeting_key = s.meeting_key
            JOIN session_drivers d ON d.session_key = p.session_key AND d.driver_number = p.driver_number
            WHERE {RACE} AND p.stop_duration IS NOT NULL
            ORDER BY p.stop_duration, p.lap_number
            LIMIT 1
        """),
        "race",
    ),
    Template(
        "pit_stops.total",
        "pit_stops",
        "easy",
        (
            "How many pit stops were made in total at {race}?",
            "What was the total number of stops at {race}?",
        ),
        _sql(f"""
            SELECT COUNT(*) AS pit_stops
            FROM pit_stops p
            JOIN sessions s ON s.session_key = p.session_key
            JOIN meetings m ON m.meeting_key = s.meeting_key
            WHERE {RACE}
        """),
        "race",
    ),
    Template(
        "pit_stops.team_average",
        "pit_stops",
        "hard",
        (
            "What was {team}'s average pit lane time at {race}?",
            "On average, how long did {team} spend in the pit lane per stop at {race}?",
        ),
        _sql(f"""
            SELECT ROUND(AVG(p.lane_duration), 3) AS average_lane_s, COUNT(*) AS stops
            FROM pit_stops p
            JOIN sessions s ON s.session_key = p.session_key
            JOIN meetings m ON m.meeting_key = s.meeting_key
            JOIN session_drivers d ON d.session_key = p.session_key AND d.driver_number = p.driver_number
            WHERE {RACE} AND {{team}} AND p.lane_duration IS NOT NULL
        """),
        "race_team",
        unseen=True,
    ),
    # --- tyres ---------------------------------------------------------------------------
    Template(
        "tyres.driver_compounds",
        "tyres",
        "easy",
        (
            "Which tyres did {driver} use at {race}, in order?",
            "What was {driver}'s tyre strategy at {race}?",
            "List {driver}'s stints and compounds at {race}.",
        ),
        _sql(f"""
            SELECT t.stint_number, t.compound, t.lap_start, t.lap_end
            FROM stints t
            JOIN sessions s ON s.session_key = t.session_key
            JOIN meetings m ON m.meeting_key = s.meeting_key
            JOIN session_drivers d ON d.session_key = t.session_key AND d.driver_number = t.driver_number
            WHERE {RACE} AND {{driver}}
            ORDER BY t.stint_number
        """),
        "race_driver",
    ),
    Template(
        "tyres.starting_compound",
        "tyres",
        "medium",
        (
            "Which drivers started {race} on {compound} tyres?",
            "Who began {race} on the {compound} compound?",
        ),
        _sql(f"""
            SELECT d.name_acronym
            FROM stints t
            JOIN sessions s ON s.session_key = t.session_key
            JOIN meetings m ON m.meeting_key = s.meeting_key
            JOIN session_drivers d ON d.session_key = t.session_key AND d.driver_number = t.driver_number
            WHERE {RACE} AND t.stint_number = 1 AND t.compound = '{{compound}}'
            ORDER BY d.name_acronym
        """),
        "race_compound",
    ),
    Template(
        "tyres.longest_stint",
        "tyres",
        "hard",
        (
            "What was the longest stint at {race}, and who ran it?",
            "Which driver did the most laps on one set of tyres at {race}?",
        ),
        _sql(f"""
            SELECT d.name_acronym, t.compound, t.lap_end - t.lap_start + 1 AS laps
            FROM stints t
            JOIN sessions s ON s.session_key = t.session_key
            JOIN meetings m ON m.meeting_key = s.meeting_key
            JOIN session_drivers d ON d.session_key = t.session_key AND d.driver_number = t.driver_number
            WHERE {RACE} AND t.lap_end IS NOT NULL AND t.lap_start IS NOT NULL
            ORDER BY laps DESC, d.name_acronym
            LIMIT 1
        """),
        "race",
    ),
    Template(
        "tyres.compound_usage",
        "tyres",
        "medium",
        (
            "How many stints were run on each compound at {race}?",
            "Break down the stints at {race} by tyre compound.",
        ),
        _sql(f"""
            SELECT t.compound, COUNT(*) AS stints
            FROM stints t
            JOIN sessions s ON s.session_key = t.session_key
            JOIN meetings m ON m.meeting_key = s.meeting_key
            WHERE {RACE}
            GROUP BY t.compound
            ORDER BY stints DESC, t.compound
        """),
        "race",
    ),
    # --- neutralisations and flags -------------------------------------------------------
    Template(
        "neutralisations.periods",
        "neutralisations",
        "easy",
        (
            "Were there any safety cars or virtual safety cars at {race}, and when?",
            "List the safety car and VSC periods of {race}.",
        ),
        _sql(f"""
            SELECT c.kind, c.start_lap, c.end_lap
            FROM safety_car_periods c
            JOIN sessions s ON s.session_key = c.session_key
            JOIN meetings m ON m.meeting_key = s.meeting_key
            WHERE {RACE}
            ORDER BY c.start_lap, c.kind
        """),
        "race",
    ),
    Template(
        "neutralisations.count",
        "neutralisations",
        "easy",
        (
            "How many {kind_text} periods were there at {race}?",
            "How often was the {kind_text} deployed at {race}?",
        ),
        _sql(f"""
            SELECT COUNT(*) AS periods
            FROM safety_car_periods c
            JOIN sessions s ON s.session_key = c.session_key
            JOIN meetings m ON m.meeting_key = s.meeting_key
            WHERE {RACE} AND c.kind = '{{kind}}'
        """),
        "race_kind",
    ),
    Template(
        "flags.blue_flags",
        "flags",
        "medium",
        (
            "How many blue flags was {driver} shown at {race}?",
            "How often did {driver} get a blue flag during {race}?",
        ),
        _sql(f"""
            SELECT COUNT(*) AS blue_flags
            FROM race_control c
            JOIN sessions s ON s.session_key = c.session_key
            JOIN meetings m ON m.meeting_key = s.meeting_key
            JOIN session_drivers d ON d.session_key = c.session_key AND d.driver_number = c.driver_number
            WHERE {RACE} AND {{driver}} AND c.flag = 'BLUE'
        """),
        "race_driver",
    ),
    Template(
        "flags.yellow_laps",
        "flags",
        "medium",
        (
            "On which laps were yellow flags shown at {race}?",
            "When were yellow or double yellow flags waved at {race}?",
        ),
        _sql(f"""
            SELECT DISTINCT c.lap_number
            FROM race_control c
            JOIN sessions s ON s.session_key = c.session_key
            JOIN meetings m ON m.meeting_key = s.meeting_key
            WHERE {RACE} AND c.flag IN ('YELLOW', 'DOUBLE YELLOW') AND c.lap_number IS NOT NULL
            ORDER BY c.lap_number
        """),
        "race",
    ),
    # --- weather -------------------------------------------------------------------------
    Template(
        "weather.track_temperature",
        "weather",
        "easy",
        (
            "What was the highest track temperature during {race}?",
            "How hot did the track get at {race}?",
        ),
        _sql(f"""
            SELECT MAX(w.track_temperature) AS max_track_c
            FROM weather w
            JOIN sessions s ON s.session_key = w.session_key
            JOIN meetings m ON m.meeting_key = s.meeting_key
            WHERE {RACE}
        """),
        "race",
    ),
    Template(
        "weather.rain",
        "weather",
        "easy",
        (
            "Did it rain during {race}?",
            "Was there any rainfall at {race}?",
        ),
        _sql(f"""
            SELECT BOOL_OR(w.rainfall) AS rained
            FROM weather w
            JOIN sessions s ON s.session_key = w.session_key
            JOIN meetings m ON m.meeting_key = s.meeting_key
            WHERE {RACE}
        """),
        "race",
    ),
    Template(
        "weather.conditions",
        "weather",
        "medium",
        (
            "What were the average air and track temperatures at {race}?",
            "Give the mean air temperature, track temperature and humidity for {race}.",
        ),
        _sql(f"""
            SELECT ROUND(AVG(w.air_temperature), 1) AS air_c, ROUND(AVG(w.track_temperature), 1) AS track_c,
                   ROUND(AVG(w.humidity), 1) AS humidity_pct
            FROM weather w
            JOIN sessions s ON s.session_key = w.session_key
            JOIN meetings m ON m.meeting_key = s.meeting_key
            WHERE {RACE}
        """),
        "race",
    ),
    # --- season --------------------------------------------------------------------------
    Template(
        "season.driver_wins",
        "season",
        "medium",
        (
            "How many races did {driver} win in {year}?",
            "What was {driver}'s win count in the {year} season?",
            "Number of {year} race victories for {driver}?",
        ),
        _sql("""
            SELECT COUNT(*) AS wins
            FROM session_results r
            JOIN sessions s ON s.session_key = r.session_key
            JOIN meetings m ON m.meeting_key = s.meeting_key
            JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number
            WHERE s.session_name = 'Race' AND m.year = {year} AND {driver} AND r.position = 1
        """),
        "season_driver",
    ),
    Template(
        "season.driver_race_points",
        "season",
        "medium",
        (
            "How many points did {driver} score in {year} races?",
            "What is {driver}'s points total from grands prix in {year}?",
        ),
        _sql("""
            SELECT SUM(r.points) AS points, COUNT(*) AS races
            FROM session_results r
            JOIN sessions s ON s.session_key = r.session_key
            JOIN meetings m ON m.meeting_key = s.meeting_key
            JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number
            WHERE s.session_name = 'Race' AND m.year = {year} AND {driver}
        """),
        "season_driver",
    ),
    Template(
        "season.driver_won_races",
        "season",
        "medium",
        (
            "Which races did {driver} win in {year}?",
            "List {driver}'s {year} grand prix victories.",
        ),
        _sql("""
            SELECT m.meeting_name
            FROM session_results r
            JOIN sessions s ON s.session_key = r.session_key
            JOIN meetings m ON m.meeting_key = s.meeting_key
            JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number
            WHERE s.session_name = 'Race' AND m.year = {year} AND {driver} AND r.position = 1
            ORDER BY m.date_start
        """),
        "season_driver",
    ),
    Template(
        "season.team_podiums",
        "season",
        "medium",
        (
            "How many podium finishes did {team} have in {year}?",
            "What was {team}'s podium count across the {year} races?",
        ),
        _sql("""
            SELECT COUNT(*) AS podiums
            FROM session_results r
            JOIN sessions s ON s.session_key = r.session_key
            JOIN meetings m ON m.meeting_key = s.meeting_key
            JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number
            WHERE s.session_name = 'Race' AND m.year = {year} AND {team} AND r.position <= 3
        """),
        "season_team",
    ),
    Template(
        "season.winners",
        "season",
        "hard",
        (
            "Which drivers won races in {year}, and how many each?",
            "Rank the {year} race winners by number of wins.",
        ),
        _sql("""
            SELECT d.name_acronym, COUNT(*) AS wins
            FROM session_results r
            JOIN sessions s ON s.session_key = r.session_key
            JOIN meetings m ON m.meeting_key = s.meeting_key
            JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number
            WHERE s.session_name = 'Race' AND m.year = {year} AND r.position = 1
            GROUP BY d.name_acronym
            ORDER BY wins DESC, d.name_acronym
        """),
        "season",
    ),
)
"""The templates; ids are unique and stable (the dataset's ids depend on them)."""
