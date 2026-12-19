"""Build the text-to-SQL dataset from the Pit Wall database, validating every query by running it.

For every template and every fitting set of values from the data (a race, a driver in
it, a lap...), the builder:

1. renders the SQL once per way of naming the race (and the driver), see :mod:`.forms`;
2. runs each through the safety check and read-only, with a timeout;
3. keeps only the names whose results agree with the canonical one (the race's full name
   and the driver's code): a name that matches other rows too is ambiguous and dropped;
4. drops value sets whose answer is empty, all NULL or longer than :data:`MAX_ROWS`;
5. writes a few phrasings of it, each with one agreeing name, and the result's digest.

Splits are by race, so test races are never seen in training: :data:`TEST_RACES` and
:data:`VALIDATION_RACES` (season questions are split by a stable hash). Templates marked
``unseen`` go to test only. The same database and seed give the same dataset::

    uv run poe build-dataset                    # DATABASE_URL from the environment or .env
    uv run poe build-dataset --seed 23 --variants 2
"""

import argparse
import dataclasses
import hashlib
import json
import os
import random
import sys
from collections import Counter
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import psycopg

from pitwall_sql import __version__
from pitwall_sql.dataset import card
from pitwall_sql.dataset.forms import Form, Race, driver_forms, race_forms, team_forms
from pitwall_sql.dataset.templates import TEMPLATES, Template
from pitwall_sql.execute import ExecutionError, Result, connect, run
from pitwall_sql.safety import UnsafeSQLError

TEST_RACES = frozenset(
    {"Monaco Grand Prix", "Italian Grand Prix", "Las Vegas Grand Prix", "Japanese Grand Prix"}
)
"""Races whose questions are only in the test split, in every season."""
VALIDATION_RACES = frozenset({"British Grand Prix", "Qatar Grand Prix"})
"""Races whose questions are only in the validation split."""
MAX_UNSEEN = 40
"""Examples kept per unseen template, so they do not dominate the test split."""
MAX_ROWS = 60
"""Longest answer kept: questions are about one race or one season."""
DRIVERS_PER_RACE = 3
TEAMS_PER_RACE = 2
LAPS_PER_RACE = 2
PAIRS_PER_RACE = 2
DATA = Path("data")


@dataclass(frozen=True)
class Values:
    """One set of values for a template: what the question is about."""

    year: int
    race: Race | None = None
    driver: tuple[str, str] | None = None  # (acronym, full name)
    driver_b: tuple[str, str] | None = None
    team: str | None = None
    lap: int | None = None
    compound: str | None = None
    kind: str | None = None

    def key(self) -> str:
        """Stable identity, for ids and hash splits."""
        race = self.race.session_key if self.race else None
        parts = [self.year, race, self.driver, self.driver_b, self.team, self.lap, self.compound, self.kind]
        return json.dumps(parts, ensure_ascii=False)


@dataclass
class Report:
    """What the build kept and dropped, and why."""

    kept: Counter[str] = field(default_factory=Counter)
    dropped: Counter[str] = field(default_factory=Counter)
    ambiguous_forms: Counter[str] = field(default_factory=Counter)


# --- values from the data -------------------------------------------------------------------


def races(conn: psycopg.Connection[Any]) -> list[Race]:
    """Every race with data, in calendar order."""
    rows = conn.execute(
        "SELECT s.session_key, m.year, m.meeting_name, m.country_name, m.location, m.circuit_short_name "
        "FROM sessions s JOIN meetings m ON m.meeting_key = s.meeting_key "
        "WHERE s.session_name = 'Race' AND s.load_status IN ('loaded', 'partial') ORDER BY m.date_start"
    ).fetchall()
    return [Race(*row) for row in rows]


def values_for(
    template: Template, conn: psycopg.Connection[Any], all_races: list[Race], rng: random.Random
) -> Iterator[Values]:
    """The value sets a template is built from."""
    needs = template.needs
    if needs.startswith("season"):
        for year in sorted({r.year for r in all_races}):
            if needs == "season":
                yield Values(year=year)
            elif needs == "season_driver":
                for driver in _season_drivers(conn, year):
                    yield Values(year=year, driver=driver)
            else:
                for team in _season_teams(conn, year):
                    yield Values(year=year, team=team)
        return
    for race in all_races:
        base = Values(year=race.year, race=race)
        if needs == "race":
            yield base
            continue
        drivers = _race_drivers(conn, race.session_key)
        if needs == "race_driver":
            for driver in rng.sample(drivers, min(DRIVERS_PER_RACE, len(drivers))):
                yield _with(base, driver=driver)
        elif needs == "race_driver_pair" and len(drivers) >= 2:
            for _ in range(PAIRS_PER_RACE):
                a, b = rng.sample(drivers, 2)
                yield _with(base, driver=a, driver_b=b)
        elif needs == "race_team":
            teams = sorted({team for _, _, team in _race_teams(conn, race.session_key)})
            for team in rng.sample(teams, min(TEAMS_PER_RACE, len(teams))):
                yield _with(base, team=team)
        elif needs in ("race_driver_lap", "race_lap"):
            last = _last_lap(conn, race.session_key)
            if last >= 3:
                for _ in range(LAPS_PER_RACE):
                    lap = rng.randint(2, last - 1)
                    pick = rng.choice(drivers) if drivers else None
                    yield _with(base, lap=lap, driver=pick if needs == "race_driver_lap" else None)
        elif needs == "race_compound":
            for compound in _starting_compounds(conn, race.session_key):
                yield _with(base, compound=compound)
        elif needs == "race_kind":
            for kind in ("SC", "VSC"):
                yield _with(base, kind=kind)


def _with(base: Values, **changes: object) -> Values:
    return dataclasses.replace(base, **changes)  # type: ignore[arg-type]


def _race_drivers(conn: psycopg.Connection[Any], session_key: int) -> list[tuple[str, str]]:
    return [(a, n) for a, n, _ in _race_teams(conn, session_key)]


def _race_teams(conn: psycopg.Connection[Any], session_key: int) -> list[tuple[str, str, str]]:
    rows = conn.execute(
        "SELECT d.name_acronym, d.full_name, d.team_name FROM session_results r "
        "JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number "
        "WHERE r.session_key = %s AND d.full_name IS NOT NULL AND d.team_name IS NOT NULL "
        "ORDER BY d.name_acronym",
        (session_key,),
    ).fetchall()
    return [(a, n, t) for a, n, t in rows]


def _season_drivers(conn: psycopg.Connection[Any], year: int) -> list[tuple[str, str]]:
    rows = conn.execute(
        "SELECT DISTINCT d.name_acronym, d.full_name FROM session_results r "
        "JOIN sessions s ON s.session_key = r.session_key JOIN meetings m ON m.meeting_key = s.meeting_key "
        "JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number "
        "WHERE s.session_name = 'Race' AND m.year = %s AND d.full_name IS NOT NULL ORDER BY 1",
        (year,),
    ).fetchall()
    return [(a, n) for a, n in rows]


def _season_teams(conn: psycopg.Connection[Any], year: int) -> list[str]:
    rows = conn.execute(
        "SELECT DISTINCT d.team_name FROM session_results r "
        "JOIN sessions s ON s.session_key = r.session_key JOIN meetings m ON m.meeting_key = s.meeting_key "
        "JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number "
        "WHERE s.session_name = 'Race' AND m.year = %s AND d.team_name IS NOT NULL ORDER BY 1",
        (year,),
    ).fetchall()
    return [t for (t,) in rows]


def _last_lap(conn: psycopg.Connection[Any], session_key: int) -> int:
    row = conn.execute(
        "SELECT COALESCE(MAX(lap_number), 0) FROM laps WHERE session_key = %s", (session_key,)
    ).fetchone()
    return int(row[0]) if row else 0


def _starting_compounds(conn: psycopg.Connection[Any], session_key: int) -> list[str]:
    rows = conn.execute(
        "SELECT DISTINCT compound FROM stints WHERE session_key = %s AND stint_number = 1 "
        "AND compound IN ('SOFT', 'MEDIUM', 'HARD') ORDER BY 1",
        (session_key,),
    ).fetchall()
    return [c for (c,) in rows]


# --- rendering and validating -------------------------------------------------------------------


@dataclass(frozen=True)
class Naming:
    """How one example names its race, drivers and team."""

    race: Form | None
    driver: Form | None
    driver_b: Form | None
    team: Form | None


def render_sql(template: Template, values: Values, naming: Naming) -> str:
    """The template's SQL for these values, named this way."""
    return template.sql.format(
        year=values.year,
        race=naming.race.on("m") if naming.race else "TRUE",
        driver=naming.driver.on("d") if naming.driver else "TRUE",
        driver_b=naming.driver_b.on("d") if naming.driver_b else "TRUE",
        team=naming.team.on("d") if naming.team else "TRUE",
        lap=values.lap,
        compound=values.compound,
        kind=values.kind,
    )


def render_question(phrasing: str, values: Values, naming: Naming) -> str:
    """One phrasing filled with these values, named this way."""
    kind_text = {"SC": "safety car", "VSC": "virtual safety car"}.get(values.kind or "", "")
    return phrasing.format(
        year=values.year,
        race=naming.race.text if naming.race else "",
        driver=naming.driver.text if naming.driver else "",
        driver_b=naming.driver_b.text if naming.driver_b else "",
        team=naming.team.text if naming.team else "",
        lap=values.lap,
        compound=(values.compound or "").lower(),
        kind_text=kind_text,
    )


def namings(template: Template, values: Values, season: list[Race]) -> tuple[Naming, list[Naming]]:
    """The canonical naming (full race name, driver code) and the alternatives to check."""
    races_ = race_forms(values.race, season) if values.race else [None]
    drivers = driver_forms(*values.driver) if values.driver else [None]
    others = driver_forms(*values.driver_b) if values.driver_b else [None]
    teams = team_forms(values.team) if values.team else [None]
    canonical = Naming(races_[0], drivers[0], others[0], teams[0])
    alternatives = [Naming(r, canonical.driver, canonical.driver_b, canonical.team) for r in races_[1:]]
    for i in range(1, len(drivers)):
        b = others[i] if values.driver_b else None  # a pair is named the same way for both
        alternatives.append(Naming(canonical.race, drivers[i], b, canonical.team))
    return canonical, alternatives


def usable(result: Result) -> str | None:
    """Why an answer is unusable, or None."""
    if not result.rows:
        return "empty"
    if all(value is None for row in result.rows for value in row):
        return "all null"
    if len(result.rows) > MAX_ROWS:
        return "too long"
    return None


def split_of(template: Template, values: Values) -> str:
    """test, validation or train: by race when there is one, else by a stable hash."""
    if template.unseen:
        return "test"
    if values.race is not None:
        if values.race.meeting_name in TEST_RACES:
            return "test"
        if values.race.meeting_name in VALIDATION_RACES:
            return "validation"
        return "train"
    bucket = int(hashlib.sha256(f"{template.id}|{values.key()}".encode()).hexdigest(), 16) % 10
    return "test" if bucket == 0 else "validation" if bucket == 1 else "train"


def build(
    conn: psycopg.Connection[Any], *, seed: int = 23, variants: int = 2
) -> tuple[list[dict[str, Any]], Report]:
    """Every validated example, and a report of what was kept and dropped."""
    rng = random.Random(seed)  # noqa: S311 - sampling for a reproducible dataset, not security
    all_races = races(conn)
    seasons = {year: [r for r in all_races if r.year == year] for year in {r.year for r in all_races}}
    examples: list[dict[str, Any]] = []
    report = Report()
    for template in TEMPLATES:
        kept: list[dict[str, Any]] = []
        for values in values_for(template, conn, all_races, rng):
            kept.extend(_examples(conn, template, values, seasons[values.year], rng, variants, report))
        if template.unseen and len(kept) > MAX_UNSEEN:
            report.dropped[f"{template.id}: over the unseen cap"] += len(kept) - MAX_UNSEEN
            kept = rng.sample(kept, MAX_UNSEEN)
        examples.extend(kept)
        report.kept[template.id] += len(kept)
    return examples, report


def _examples(
    conn: psycopg.Connection[Any],
    template: Template,
    values: Values,
    season: list[Race],
    rng: random.Random,
    variants: int,
    report: Report,
) -> list[dict[str, Any]]:
    canonical, alternatives = namings(template, values, season)
    try:
        gold = run(conn, render_sql(template, values, canonical))
    except (ExecutionError, UnsafeSQLError) as error:
        report.dropped[f"{template.id}: {type(error).__name__}"] += 1
        return []
    if reason := usable(gold):
        report.dropped[f"{template.id}: {reason}"] += 1
        return []
    agreeing = [canonical]
    for naming in alternatives:
        try:
            same = run(conn, render_sql(template, values, naming)).digest == gold.digest
        except (ExecutionError, UnsafeSQLError):
            same = False
        if same:
            agreeing.append(naming)
        else:
            kinds = [f.kind for f in (naming.race, naming.driver) if f is not None]
            report.ambiguous_forms["+".join(kinds)] += 1
    chosen = rng.sample(agreeing, min(variants, len(agreeing)))
    phrasings = rng.sample(range(len(template.questions)), min(len(chosen), len(template.questions)))
    examples = []
    for naming, phrasing in zip(chosen, phrasings, strict=False):
        sql = render_sql(template, values, naming)
        question = render_question(template.questions[phrasing], values, naming)
        examples.append(_record(template, values, naming, question, sql, gold))
    return examples


def _record(
    template: Template, values: Values, naming: Naming, question: str, sql: str, gold: Result
) -> dict[str, Any]:
    ident = hashlib.sha256(f"{template.id}|{values.key()}|{question}".encode()).hexdigest()[:12]
    return {
        "id": f"{template.id}-{ident}",
        "split": split_of(template, values),
        "question": question,
        "sql": sql,
        "template_id": template.id,
        "category": template.category,
        "difficulty": template.difficulty,
        "unseen_template": template.unseen,
        "year": values.year,
        "race": values.race.meeting_name if values.race else None,
        "naming": {
            "race": naming.race.kind if naming.race else None,
            "driver": naming.driver.kind if naming.driver else None,
        },
        "result": {
            "columns": gold.columns,
            "row_count": len(gold.rows),
            "digest": gold.digest,
            "unordered_digest": gold.unordered_digest,
            "preview": gold.rows[:3],
        },
    }


# --- writing ------------------------------------------------------------------------------------


SPLITS = ("train", "validation", "test")


def write(
    examples: Sequence[dict[str, Any]], report: Report, out: Path, *, seed: int, variants: int
) -> dict[str, Any]:
    """Write ``{train,validation,test}.jsonl``, ``stats.json`` and the card ``README.md``."""
    out.mkdir(parents=True, exist_ok=True)
    ordered = sorted(examples, key=lambda e: e["id"])
    for split in SPLITS:
        lines = [json.dumps(e, ensure_ascii=False, sort_keys=True) for e in ordered if e["split"] == split]
        (out / f"{split}.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    stats = statistics(ordered, report, seed=seed, variants=variants)
    (out / "stats.json").write_text(
        json.dumps(stats, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8"
    )
    (out / "README.md").write_text(card.render(stats), encoding="utf-8")
    return stats


def statistics(
    examples: Sequence[dict[str, Any]], report: Report, *, seed: int, variants: int
) -> dict[str, Any]:
    """Counts by split, category, difficulty and template, and the build's settings."""

    def by(field_: str) -> dict[str, dict[str, int]]:
        table: dict[str, dict[str, int]] = {}
        for e in examples:
            row = table.setdefault(str(e[field_]), dict.fromkeys(SPLITS, 0))
            row[e["split"]] += 1
        return dict(sorted(table.items()))

    return {
        "builder": f"pitwall-sql {__version__}",
        "seed": seed,
        "variants": variants,
        "seasons": sorted({e["year"] for e in examples}),
        "examples": dict(Counter(e["split"] for e in examples)),
        "by_category": by("category"),
        "by_difficulty": by("difficulty"),
        "by_template": by("template_id"),
        "unseen_templates": sorted({e["template_id"] for e in examples if e["unseen_template"]}),
        "max_rows": MAX_ROWS,
        "max_unseen": MAX_UNSEEN,
        "test_races": sorted(TEST_RACES),
        "validation_races": sorted(VALIDATION_RACES),
        "dropped": dict(sorted(report.dropped.items())),
        "ambiguous_namings_dropped": dict(sorted(report.ambiguous_forms.items())),
    }


def main(argv: Sequence[str] | None = None) -> int:
    """Build the dataset; returns the exit code."""
    parser = argparse.ArgumentParser(prog="poe build-dataset", description=__doc__.splitlines()[0])
    parser.add_argument("--database-url", default=os.environ.get("DATABASE_URL"))
    parser.add_argument("--output", type=Path, default=DATA)
    parser.add_argument("--seed", type=int, default=23)
    parser.add_argument("--variants", type=int, default=2, help="Phrasings per set of values (default 2).")
    args = parser.parse_args(argv)
    if not args.database_url:
        print("error: set DATABASE_URL (the read-only login) or pass --database-url", file=sys.stderr)
        return 2
    with connect(args.database_url) as conn:
        examples, report = build(conn, seed=args.seed, variants=args.variants)
    stats = write(examples, report, args.output, seed=args.seed, variants=args.variants)
    print(json.dumps({"examples": stats["examples"], "seasons": stats["seasons"]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
