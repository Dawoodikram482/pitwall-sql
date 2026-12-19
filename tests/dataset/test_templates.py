import string

import pytest

from pitwall_sql.dataset.build import Naming, Values, render_question, render_sql
from pitwall_sql.dataset.forms import Race, driver_forms, race_forms, team_forms
from pitwall_sql.dataset.templates import TEMPLATES, Template
from pitwall_sql.safety import check

RACE = Race(11388, 2026, "Singapore Grand Prix", "Singapore", "Marina Bay", "Singapore")
VALUES = Values(
    year=2026,
    race=RACE,
    driver=("VER", "Max VERSTAPPEN"),
    driver_b=("LEC", "Charles LECLERC"),
    team="Ferrari",
    lap=10,
    compound="SOFT",
    kind="VSC",
)
NAMING = Naming(
    race_forms(RACE, [RACE])[0],
    driver_forms("VER", "Max VERSTAPPEN")[0],
    driver_forms("LEC", "Charles LECLERC")[0],
    team_forms("Ferrari")[0],
)
QUESTION_SLOTS = {"year", "race", "driver", "driver_b", "team", "lap", "compound", "kind_text"}
SQL_SLOTS = {"year", "race", "driver", "driver_b", "team", "lap", "compound", "kind"}


def slots(text: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


def test_ids_are_unique_and_every_category_is_covered() -> None:
    ids = [t.id for t in TEMPLATES]

    assert len(ids) == len(set(ids))
    assert {t.category for t in TEMPLATES} == {
        "results", "grid", "pace", "pit_stops", "tyres", "neutralisations", "flags", "weather", "season",
    }  # fmt: skip
    assert sum(t.unseen for t in TEMPLATES) == 3


@pytest.mark.parametrize("template", TEMPLATES, ids=lambda t: t.id)
def test_every_template_renders_to_safe_sql(template: Template) -> None:
    assert len(template.questions) >= 2
    assert slots(template.sql) <= SQL_SLOTS
    for phrasing in template.questions:
        assert slots(phrasing) <= QUESTION_SLOTS
        assert render_question(phrasing, VALUES, NAMING).endswith(("?", "."))
    sql = render_sql(template, VALUES, NAMING)
    check(sql)
    assert "{" not in sql
    assert sql == " ".join(sql.split())  # one line, single spaces


@pytest.mark.parametrize("template", TEMPLATES, ids=lambda t: t.id)
def test_questions_name_what_the_sql_filters_on(template: Template) -> None:
    sql_slots, question_slots = slots(template.sql), set().union(*(slots(q) for q in template.questions))
    for slot in ("race", "driver", "driver_b", "team", "lap", "compound"):
        if slot in sql_slots:
            assert all(slot in slots(q) for q in template.questions), slot
    if "kind" in sql_slots:
        assert "kind_text" in question_slots
