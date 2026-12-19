from pitwall_sql.dataset.forms import Race, driver_forms, quote, race_forms, team_forms

SINGAPORE = Race(11388, 2026, "Singapore Grand Prix", "Singapore", "Marina Bay", "Singapore")
MIAMI = Race(11280, 2026, "Miami Grand Prix", "United States", "Miami Gardens", "Miami")
AUSTIN = Race(11396, 2026, "United States Grand Prix", "United States", "Austin", "Austin")


def test_a_race_has_one_form_per_column() -> None:
    forms = {f.kind: f for f in race_forms(SINGAPORE, [SINGAPORE, MIAMI])}

    assert forms["name"].text == "the 2026 Singapore Grand Prix"
    assert forms["name"].on("m") == "m.meeting_name = 'Singapore Grand Prix'"
    assert forms["short"].text == "the 2026 Singapore GP"
    assert forms["short"].on("m") == "m.meeting_name ILIKE '%Singapore%'"
    assert forms["location"].text == "Marina Bay in 2026"
    assert forms["circuit"].on("x") == "x.circuit_short_name = 'Singapore'"
    assert forms["country"].text == "the 2026 race in Singapore"


def test_a_shared_country_is_not_a_name() -> None:
    kinds = [f.kind for f in race_forms(MIAMI, [MIAMI, AUSTIN, SINGAPORE])]

    assert "country" not in kinds


def test_drivers_by_code_surname_and_full_name() -> None:
    code, surname, full = driver_forms("VER", "Max VERSTAPPEN")

    assert (code.text, code.on("d")) == ("VER", "d.name_acronym = 'VER'")
    assert (surname.text, surname.on("d")) == ("Verstappen", "d.full_name ILIKE '%Verstappen'")
    assert (full.text, full.on("d")) == ("Max Verstappen", "d.full_name ILIKE 'Max Verstappen'")
    assert [f.text for f in driver_forms("ZHO", "ZHOU")] == ["ZHO", "Zhou", "Zhou"]


def test_quotes_are_escaped_and_teams_named_as_stored() -> None:
    assert quote("D'Ambrosio") == "'D''Ambrosio'"
    (team,) = team_forms("Red Bull Racing")
    assert team.on("d") == "d.team_name = 'Red Bull Racing'"
