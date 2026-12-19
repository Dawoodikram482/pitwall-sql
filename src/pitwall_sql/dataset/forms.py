"""How a question can name a race, a driver or a team, and the SQL filter each name means.

People name the same race in several ways ("the 2026 Singapore Grand Prix", "the 2026
Singapore GP", "Marina Bay in 2026", "the 2026 race in Japan"). Each way filters on the
column it comes from, so the model learns to link the words in a question to the schema
rather than memorise one spelling. Values are written exactly as stored ('Monza',
'São Paulo Grand Prix'), except the short form, which matches the name with ILIKE as
typed.

The dataset builder runs every form of the same race and keeps only those that return
the same rows: a name that also fits another race ("Spain" in a season with two Spanish
races) is dropped there, not guessed.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Form:
    """One way of naming something: the words in the question and the SQL filter.

    ``sql`` is a format string with ``{a}``, the table alias the filter applies to.
    """

    kind: str
    text: str
    sql: str

    def on(self, alias: str) -> str:
        """The filter on table alias ``alias``."""
        return self.sql.format(a=alias)


@dataclass(frozen=True)
class Race:
    """A race session and the names its weekend goes by."""

    session_key: int
    year: int
    meeting_name: str
    country: str
    location: str
    circuit: str


def quote(value: str) -> str:
    """A SQL string literal."""
    return "'" + value.replace("'", "''") + "'"


def race_forms(race: Race, season: list[Race]) -> list[Form]:
    """Every way to name ``race``; ``season`` is used to leave out country names it shares."""
    y = race.year
    stem = race.meeting_name.removesuffix(" Grand Prix")
    forms = [
        Form("name", f"the {y} {race.meeting_name}", f"{{a}}.meeting_name = {quote(race.meeting_name)}"),
        Form("short", f"the {y} {stem} GP", f"{{a}}.meeting_name ILIKE {quote('%' + stem + '%')}"),
        Form("location", f"{race.location} in {y}", f"{{a}}.location = {quote(race.location)}"),
        Form(
            "circuit", f"the {y} race at {race.circuit}", f"{{a}}.circuit_short_name = {quote(race.circuit)}"
        ),
    ]
    if sum(r.country == race.country for r in season) == 1:
        forms.append(
            Form("country", f"the {y} race in {race.country}", f"{{a}}.country_name = {quote(race.country)}")
        )
    return forms


def driver_forms(acronym: str, full_name: str) -> list[Form]:
    """``VER``, ``Verstappen`` and ``Max Verstappen`` for a driver stored as 'Max VERSTAPPEN'."""
    first, _, last = full_name.partition(" ")
    surname = last.title() if last else first.title()
    readable = f"{first} {surname}" if last else surname
    return [
        Form("code", acronym, f"{{a}}.name_acronym = {quote(acronym)}"),
        Form("surname", surname, f"{{a}}.full_name ILIKE {quote('%' + surname)}"),
        Form("full_name", readable, f"{{a}}.full_name ILIKE {quote(readable)}"),
    ]


def team_forms(team: str) -> list[Form]:
    """A team by its name as stored."""
    return [Form("team", team, f"{{a}}.team_name = {quote(team)}")]
