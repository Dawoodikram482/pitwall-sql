# Free-form questions: review sheet

Written by `python -m pitwall_sql.freeform verify`. For each question: is it something a
fan would ask, and is the answer what they would mean? Disagree with a reading in
`freeform/questions.toml` (`note`), not here: this file is regenerated.

120 of 120 questions pass.

## results.01 (easy): who took the chequered flag first in Las Vegas in 2024?

```sql
SELECT d.name_acronym FROM session_results r JOIN sessions s ON s.session_key = r.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number WHERE s.session_name = 'Race' AND m.year = 2024 AND m.meeting_name = 'Las Vegas Grand Prix' AND r.position = 1
```

Answer (1 row):

| name_acronym |
| --- |
| RUS |

Also accepted: the drivers named by full name or number.

## results.02 (easy): Japanese GP 2025 - who finished 4th, 5th and 6th?

```sql
SELECT r.position, d.name_acronym FROM session_results r JOIN sessions s ON s.session_key = r.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number WHERE s.session_name = 'Race' AND m.year = 2025 AND m.meeting_name = 'Japanese Grand Prix' AND r.position BETWEEN 4 AND 6 ORDER BY r.position
```

Answer (3 rows):

| position | name_acronym |
| --- | --- |
| 4 | LEC |
| 5 | RUS |
| 6 | ANT |

Also accepted: the drivers named by full name or number.

## results.03 (medium): How many cars were classified at the end of the 2023 Monaco Grand Prix?

*Reading:* Classified = has a finishing position.

```sql
SELECT COUNT(*) AS classified FROM session_results r JOIN sessions s ON s.session_key = r.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2023 AND m.meeting_name = 'Monaco Grand Prix' AND r.position IS NOT NULL
```

Answer (1 row):

| classified |
| --- |
| 19 |

## results.04 (medium): Which team took home the most points from Monza in 2025?

```sql
SELECT d.team_name, SUM(r.points) AS points FROM session_results r JOIN sessions s ON s.session_key = r.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number WHERE s.session_name = 'Race' AND m.year = 2025 AND m.meeting_name = 'Italian Grand Prix' GROUP BY d.team_name ORDER BY points DESC, d.team_name LIMIT 1
```

Answer (1 row):

| team_name | points |
| --- | --- |
| McLaren | 33 |

## results.05 (easy): give me the top ten from the 2026 Italian Grand Prix

```sql
SELECT r.position, d.name_acronym FROM session_results r JOIN sessions s ON s.session_key = r.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number WHERE s.session_name = 'Race' AND m.year = 2026 AND m.meeting_name = 'Italian Grand Prix' AND r.position <= 10 ORDER BY r.position
```

Answer (10 rows):

| position | name_acronym |
| --- | --- |
| 1 | ANT |
| 2 | RUS |
| 3 | VER |
| 4 | NOR |
| 5 | PIA |
| ... 5 more |

Also accepted: the drivers named by full name or number.

## results.06 (easy): How far behind the winner did Hamilton finish at Suzuka in 2024, in seconds?

```sql
SELECT r.gap_to_leader_s FROM session_results r JOIN sessions s ON s.session_key = r.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number WHERE s.session_name = 'Race' AND m.year = 2024 AND m.meeting_name = 'Japanese Grand Prix' AND d.name_acronym = 'HAM'
```

Answer (1 row):

| gap_to_leader_s |
| --- |
| 48.626 |

## results.07 (medium): Did both Ferraris score points at Monaco in 2024?

```sql
SELECT BOOL_AND(r.points > 0) AS both_scored FROM session_results r JOIN sessions s ON s.session_key = r.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number WHERE s.session_name = 'Race' AND m.year = 2024 AND m.meeting_name = 'Monaco Grand Prix' AND d.team_name = 'Ferrari'
```

Answer (1 row):

| both_scored |
| --- |
| True |

## results.08 (hard): Which drivers scored points at the 2025 Las Vegas race despite starting outside the top ten?

```sql
SELECT d.name_acronym FROM session_results r JOIN starting_grid g ON g.session_key = r.session_key AND g.driver_number = r.driver_number JOIN sessions s ON s.session_key = r.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number WHERE s.session_name = 'Race' AND m.year = 2025 AND m.meeting_name = 'Las Vegas Grand Prix' AND r.points > 0 AND g.position > 10 ORDER BY d.name_acronym
```

Answer (5 rows):

| name_acronym |
| --- |
| ANT |
| BEA |
| HAM |
| HUL |
| OCO |

Also accepted: the drivers named by full name or number.

## results.09 (medium): What was the winner's race time at Suzuka in 2023, in minutes rounded to one decimal?

```sql
SELECT ROUND(r.duration_s / 60, 1) AS minutes FROM session_results r JOIN sessions s ON s.session_key = r.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number WHERE s.session_name = 'Race' AND m.year = 2023 AND m.meeting_name = 'Japanese Grand Prix' AND r.position = 1
```

Answer (1 row):

| minutes |
| --- |
| 91 |

## results.10 (easy): Who dropped out of the 2026 Monaco Grand Prix?

*Reading:* Dropped out = DNF.

```sql
SELECT d.name_acronym FROM session_results r JOIN sessions s ON s.session_key = r.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number WHERE s.session_name = 'Race' AND m.year = 2026 AND m.meeting_name = 'Monaco Grand Prix' AND r.dnf ORDER BY d.name_acronym
```

Answer (7 rows):

| name_acronym |
| --- |
| BEA |
| BOT |
| LEC |
| NOR |
| SAI |
| ... 2 more |

Also accepted: the drivers named by full name or number.

## results.11 (medium): Points scored by Red Bull Racing and McLaren at the 2025 Japanese Grand Prix, per team

```sql
SELECT d.team_name, SUM(r.points) AS points FROM session_results r JOIN sessions s ON s.session_key = r.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number WHERE s.session_name = 'Race' AND m.year = 2025 AND m.meeting_name = 'Japanese Grand Prix' AND d.team_name IN ('Red Bull Racing', 'McLaren') GROUP BY d.team_name ORDER BY d.team_name
```

Answer (2 rows):

| team_name | points |
| --- | --- |
| McLaren | 33 |
| Red Bull Racing | 25 |

## results.12 (easy): Who was the last classified finisher in Monaco 2025?

```sql
SELECT d.name_acronym FROM session_results r JOIN sessions s ON s.session_key = r.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number WHERE s.session_name = 'Race' AND m.year = 2025 AND m.meeting_name = 'Monaco Grand Prix' AND r.position = (SELECT MAX(r2.position) FROM session_results r2 WHERE r2.session_key = r.session_key)
```

Answer (1 row):

| name_acronym |
| --- |
| ANT |

Also accepted: the drivers named by full name or number.

## results.13 (hard): Name everyone who finished on the same lap as the winner in Las Vegas 2026.

*Reading:* Includes the winner.

```sql
SELECT d.name_acronym FROM session_results r JOIN sessions s ON s.session_key = r.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number WHERE s.session_name = 'Race' AND m.year = 2026 AND m.meeting_name = 'Las Vegas Grand Prix' AND r.position IS NOT NULL AND r.number_of_laps = (SELECT w.number_of_laps FROM session_results w WHERE w.session_key = r.session_key AND w.position = 1) ORDER BY r.position
```

Answer (18 rows):

| name_acronym |
| --- |
| VER |
| NOR |
| PIA |
| ANT |
| GAS |
| ... 13 more |

Also accepted: the drivers named by full name or number.

## results.14 (easy): Was anybody disqualified at the 2024 Las Vegas Grand Prix?

```sql
SELECT BOOL_OR(r.dsq) AS anyone_disqualified FROM session_results r JOIN sessions s ON s.session_key = r.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2024 AND m.meeting_name = 'Las Vegas Grand Prix'
```

Answer (1 row):

| anyone_disqualified |
| --- |
| False |

## results.15 (hard): Of the drivers who started 16th or lower at Monza 2023, who finished best?

```sql
SELECT d.name_acronym FROM session_results r JOIN starting_grid g ON g.session_key = r.session_key AND g.driver_number = r.driver_number JOIN sessions s ON s.session_key = r.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number WHERE s.session_name = 'Race' AND m.year = 2023 AND m.meeting_name = 'Italian Grand Prix' AND g.position >= 16 AND r.position IS NOT NULL ORDER BY r.position LIMIT 1
```

Answer (1 row):

| name_acronym |
| --- |
| ZHO |

Also accepted: the drivers named by full name or number.

## results.16 (medium): the three best teams on points at the 2026 Japanese Grand Prix?

```sql
SELECT d.team_name, SUM(r.points) AS points FROM session_results r JOIN sessions s ON s.session_key = r.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number WHERE s.session_name = 'Race' AND m.year = 2026 AND m.meeting_name = 'Japanese Grand Prix' GROUP BY d.team_name ORDER BY points DESC, d.team_name LIMIT 3
```

Answer (3 rows):

| team_name | points |
| --- | --- |
| Mercedes | 37 |
| McLaren | 28 |
| Ferrari | 23 |

## results.17 (hard): Which drivers beat their team-mate at the 2025 Monaco Grand Prix?

*Reading:* Teams with two drivers; the better finisher beat the other (a classified finish beats a retirement).

```sql
WITH ranked AS (SELECT d.name_acronym, d.team_name, r.position, ROW_NUMBER() OVER (PARTITION BY d.team_name ORDER BY r.position NULLS LAST) AS team_rank, COUNT(*) OVER (PARTITION BY d.team_name) AS drivers FROM session_results r JOIN sessions s ON s.session_key = r.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number WHERE s.session_name = 'Race' AND m.year = 2025 AND m.meeting_name = 'Monaco Grand Prix') SELECT name_acronym FROM ranked WHERE team_rank = 1 AND drivers = 2 AND position IS NOT NULL ORDER BY name_acronym
```

Answer (10 rows):

| name_acronym |
| --- |
| ALB |
| BOR |
| COL |
| HAD |
| LEC |
| ... 5 more |

## results.18 (easy): How many drivers weren't classified in Monaco in 2023?

```sql
SELECT COUNT(*) AS not_classified FROM session_results r JOIN sessions s ON s.session_key = r.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2023 AND m.meeting_name = 'Monaco Grand Prix' AND r.position IS NULL
```

Answer (1 row):

| not_classified |
| --- |
| 1 |

## results.19 (medium): Where did the two Mercedes drivers finish at Monza in 2025?

```sql
SELECT d.name_acronym, r.position FROM session_results r JOIN sessions s ON s.session_key = r.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number WHERE s.session_name = 'Race' AND m.year = 2025 AND m.meeting_name = 'Italian Grand Prix' AND d.team_name = 'Mercedes' ORDER BY r.position NULLS LAST, d.name_acronym
```

Answer (2 rows):

| name_acronym | position |
| --- | --- |
| RUS | 5 |
| ANT | 9 |

Also accepted: the drivers named by full name or number.

## results.20 (medium): Which Japanese GP of 2023 to 2026 had the smallest winning margin, and how small?

*Reading:* Margin = second place's gap to the winner.

```sql
SELECT m.year, r.gap_to_leader_s FROM session_results r JOIN sessions s ON s.session_key = r.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.meeting_name = 'Japanese Grand Prix' AND r.position = 2 AND r.gap_to_leader_s IS NOT NULL ORDER BY r.gap_to_leader_s LIMIT 1
```

Answer (1 row):

| year | gap_to_leader_s |
| --- | --- |
| 2025 | 1.423 |

## grid.01 (easy): pole position at suzuka 2024?

```sql
SELECT d.name_acronym FROM starting_grid g JOIN sessions s ON s.session_key = g.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = g.session_key AND d.driver_number = g.driver_number WHERE s.session_name = 'Race' AND m.year = 2024 AND m.meeting_name = 'Japanese Grand Prix' AND g.position = 1
```

Answer (1 row):

| name_acronym |
| --- |
| VER |

Also accepted: the drivers named by full name or number.

## grid.02 (easy): Who lined up on the front row in Las Vegas 2025?

```sql
SELECT g.position, d.name_acronym FROM starting_grid g JOIN sessions s ON s.session_key = g.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = g.session_key AND d.driver_number = g.driver_number WHERE s.session_name = 'Race' AND m.year = 2025 AND m.meeting_name = 'Las Vegas Grand Prix' AND g.position <= 2 ORDER BY g.position
```

Answer (2 rows):

| position | name_acronym |
| --- | --- |
| 1 | NOR |
| 2 | VER |

Also accepted: the drivers named by full name or number.

## grid.03 (medium): Did the pole-sitter go on to win the 2023 Italian Grand Prix?

```sql
SELECT (r.position = 1) AS pole_sitter_won FROM starting_grid g JOIN session_results r ON r.session_key = g.session_key AND r.driver_number = g.driver_number JOIN sessions s ON s.session_key = g.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2023 AND m.meeting_name = 'Italian Grand Prix' AND g.position = 1
```

Answer (1 row):

| pole_sitter_won |
| --- |
| False |

## grid.04 (easy): Who started from the back of the grid at Monaco 2026?

```sql
SELECT d.name_acronym FROM starting_grid g JOIN sessions s ON s.session_key = g.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = g.session_key AND d.driver_number = g.driver_number WHERE s.session_name = 'Race' AND m.year = 2026 AND m.meeting_name = 'Monaco Grand Prix' AND g.position = (SELECT MAX(g2.position) FROM starting_grid g2 WHERE g2.session_key = g.session_key)
```

Answer (1 row):

| name_acronym |
| --- |
| STR |

Also accepted: the drivers named by full name or number.

## grid.05 (medium): How many places did the 2024 Las Vegas winner make up from where he started?

```sql
SELECT g.position - r.position AS places_gained FROM session_results r JOIN starting_grid g ON g.session_key = r.session_key AND g.driver_number = r.driver_number JOIN sessions s ON s.session_key = r.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2024 AND m.meeting_name = 'Las Vegas Grand Prix' AND r.position = 1
```

Answer (1 row):

| places_gained |
| --- |
| 0 |

## grid.06 (hard): Who lost the most places between the grid and the flag at Monza in 2025?

*Reading:* Classified finishers only (a retirement has no finishing position); ties are all listed.

```sql
SELECT d.name_acronym, r.position - g.position AS places_lost FROM session_results r JOIN starting_grid g ON g.session_key = r.session_key AND g.driver_number = r.driver_number JOIN sessions s ON s.session_key = r.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number WHERE s.session_name = 'Race' AND m.year = 2025 AND m.meeting_name = 'Italian Grand Prix' AND r.position - g.position = (SELECT MAX(r2.position - g2.position) FROM session_results r2 JOIN starting_grid g2 ON g2.session_key = r2.session_key AND g2.driver_number = r2.driver_number WHERE r2.session_key = r.session_key) ORDER BY d.name_acronym
```

Answer (1 row):

| name_acronym | places_lost |
| --- | --- |
| TSU | 4 |

Also accepted: the drivers named by full name or number.

## grid.07 (easy): What lap time put someone on pole for the 2026 Italian GP?

```sql
SELECT g.quali_lap_duration FROM starting_grid g JOIN sessions s ON s.session_key = g.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2026 AND m.meeting_name = 'Italian Grand Prix' AND g.position = 1
```

Answer (1 row):

| quali_lap_duration |
| --- |
| 81.786 |

## grid.08 (medium): By how many seconds was pole faster than second on the grid for the 2023 Japanese Grand Prix?

```sql
SELECT MAX(g.quali_lap_duration) FILTER (WHERE g.position = 2) - MAX(g.quali_lap_duration) FILTER (WHERE g.position = 1) AS gap_s FROM starting_grid g JOIN sessions s ON s.session_key = g.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2023 AND m.meeting_name = 'Japanese Grand Prix'
```

Answer (1 row):

| gap_s |
| --- |
| 0.581 |

## grid.09 (medium): which williams driver started higher at monaco 2025

```sql
SELECT d.name_acronym FROM starting_grid g JOIN sessions s ON s.session_key = g.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = g.session_key AND d.driver_number = g.driver_number WHERE s.session_name = 'Race' AND m.year = 2025 AND m.meeting_name = 'Monaco Grand Prix' AND d.team_name = 'Williams' ORDER BY g.position LIMIT 1
```

Answer (1 row):

| name_acronym |
| --- |
| ALB |

Also accepted: the drivers named by full name or number.

## grid.10 (hard): On average, where did the top three finishers start at Las Vegas 2023? One decimal please.

```sql
SELECT ROUND(AVG(g.position), 1) AS average_grid FROM session_results r JOIN starting_grid g ON g.session_key = r.session_key AND g.driver_number = r.driver_number JOIN sessions s ON s.session_key = r.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2023 AND m.meeting_name = 'Las Vegas Grand Prix' AND r.position <= 3
```

Answer (1 row):

| average_grid |
| --- |
| 4.7 |

## pace.01 (easy): who had the quickest lap in vegas 2024

```sql
SELECT d.name_acronym FROM laps l JOIN sessions s ON s.session_key = l.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = l.session_key AND d.driver_number = l.driver_number WHERE s.session_name = 'Race' AND m.year = 2024 AND m.meeting_name = 'Las Vegas Grand Prix' AND l.lap_duration IS NOT NULL ORDER BY l.lap_duration, l.lap_number LIMIT 1
```

Answer (1 row):

| name_acronym |
| --- |
| NOR |

Also accepted: the drivers named by full name or number.

## pace.02 (medium): The five fastest laps of the 2025 Italian Grand Prix - who, which lap, what time?

```sql
SELECT d.name_acronym, l.lap_number, l.lap_duration FROM laps l JOIN sessions s ON s.session_key = l.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = l.session_key AND d.driver_number = l.driver_number WHERE s.session_name = 'Race' AND m.year = 2025 AND m.meeting_name = 'Italian Grand Prix' AND l.lap_duration IS NOT NULL ORDER BY l.lap_duration, d.name_acronym, l.lap_number LIMIT 5
```

Answer (5 rows):

| name_acronym | lap_number | lap_duration |
| --- | --- | --- |
| NOR | 53 | 80.901 |
| VER | 52 | 81.003 |
| NOR | 48 | 81.038 |
| VER | 53 | 81.1 |
| NOR | 50 | 81.123 |

Also accepted: the drivers named by full name or number.

## pace.03 (medium): Hamilton's slowest racing lap at Suzuka 2025, not counting lap 1 or laps in and out of the pits

```sql
SELECT MAX(l.lap_duration) AS slowest_lap_s FROM laps l JOIN sessions s ON s.session_key = l.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = l.session_key AND d.driver_number = l.driver_number WHERE s.session_name = 'Race' AND m.year = 2025 AND m.meeting_name = 'Japanese Grand Prix' AND d.name_acronym = 'HAM' AND l.lap_number > 1 AND NOT l.is_pit_in_lap AND NOT l.is_pit_out_lap
```

Answer (1 row):

| slowest_lap_s |
| --- |
| 95.275 |

## pace.04 (easy): How many laps was Max out front at Monaco 2023?

```sql
SELECT COUNT(*) AS laps_led FROM laps l JOIN sessions s ON s.session_key = l.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = l.session_key AND d.driver_number = l.driver_number WHERE s.session_name = 'Race' AND m.year = 2023 AND m.meeting_name = 'Monaco Grand Prix' AND d.name_acronym = 'VER' AND l.position = 1
```

Answer (1 row):

| laps_led |
| --- |
| 78 |

## pace.05 (hard): Which drivers led at least one lap at Monza in 2024?

```sql
SELECT DISTINCT d.name_acronym FROM laps l JOIN sessions s ON s.session_key = l.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = l.session_key AND d.driver_number = l.driver_number WHERE s.session_name = 'Race' AND m.year = 2024 AND m.meeting_name = 'Italian Grand Prix' AND l.position = 1 ORDER BY d.name_acronym
```

Answer (5 rows):

| name_acronym |
| --- |
| LEC |
| PER |
| PIA |
| SAI |
| VER |

Also accepted: the drivers named by full name or number.

## pace.06 (easy): Top speed anyone hit through the speed trap in Las Vegas 2025?

```sql
SELECT MAX(l.st_speed) AS top_speed_kmh FROM laps l JOIN sessions s ON s.session_key = l.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2025 AND m.meeting_name = 'Las Vegas Grand Prix'
```

Answer (1 row):

| top_speed_kmh |
| --- |
| 358 |

## pace.07 (medium): who was quickest through the speed trap at monza 2023 and how quick

```sql
SELECT d.name_acronym, MAX(l.st_speed) AS top_speed_kmh FROM laps l JOIN sessions s ON s.session_key = l.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = l.session_key AND d.driver_number = l.driver_number WHERE s.session_name = 'Race' AND m.year = 2023 AND m.meeting_name = 'Italian Grand Prix' AND l.st_speed IS NOT NULL GROUP BY d.name_acronym ORDER BY top_speed_kmh DESC, d.name_acronym LIMIT 1
```

Answer (1 row):

| name_acronym | top_speed_kmh |
| --- | --- |
| HAM | 359 |

Also accepted: the drivers named by full name or number.

## pace.08 (medium): Norris vs Piastri, best lap each at the 2025 Japanese Grand Prix

```sql
SELECT d.name_acronym, MIN(l.lap_duration) AS best_lap_s FROM laps l JOIN sessions s ON s.session_key = l.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = l.session_key AND d.driver_number = l.driver_number WHERE s.session_name = 'Race' AND m.year = 2025 AND m.meeting_name = 'Japanese Grand Prix' AND d.name_acronym IN ('NOR', 'PIA') GROUP BY d.name_acronym ORDER BY d.name_acronym
```

Answer (2 rows):

| name_acronym | best_lap_s |
| --- | --- |
| NOR | 91.116 |
| PIA | 91.039 |

Also accepted: the drivers named by full name or number.

## pace.09 (medium): Leclerc's average lap time over laps 2 to 20 at Monaco 2024, to three decimals

```sql
SELECT ROUND(AVG(l.lap_duration), 3) AS average_lap_s FROM laps l JOIN sessions s ON s.session_key = l.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = l.session_key AND d.driver_number = l.driver_number WHERE s.session_name = 'Race' AND m.year = 2024 AND m.meeting_name = 'Monaco Grand Prix' AND d.name_acronym = 'LEC' AND l.lap_number BETWEEN 2 AND 20
```

Answer (1 row):

| average_lap_s |
| --- |
| 85.715 |

## pace.10 (hard): On how many laps did Verstappen go under 1:36 in the 2026 Las Vegas race?

*Reading:* 1:36 = 96 seconds.

```sql
SELECT COUNT(*) AS laps FROM laps l JOIN sessions s ON s.session_key = l.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = l.session_key AND d.driver_number = l.driver_number WHERE s.session_name = 'Race' AND m.year = 2026 AND m.meeting_name = 'Las Vegas Grand Prix' AND d.name_acronym = 'VER' AND l.lap_duration < 96
```

Answer (1 row):

| laps |
| --- |
| 0 |

## pace.11 (medium): Best middle sector at Suzuka in 2024 - whose was it?

```sql
SELECT d.name_acronym FROM laps l JOIN sessions s ON s.session_key = l.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = l.session_key AND d.driver_number = l.driver_number WHERE s.session_name = 'Race' AND m.year = 2024 AND m.meeting_name = 'Japanese Grand Prix' AND l.sector_2 IS NOT NULL ORDER BY l.sector_2, l.lap_number LIMIT 1
```

Answer (1 row):

| name_acronym |
| --- |
| HAM |

Also accepted: the drivers named by full name or number.

## pace.12 (hard): Where was Russell running at half distance of the 2025 Italian Grand Prix?

*Reading:* Half distance = the race's last lap number divided by two, rounded down.

```sql
SELECT l.position FROM laps l JOIN sessions s ON s.session_key = l.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = l.session_key AND d.driver_number = l.driver_number WHERE s.session_name = 'Race' AND m.year = 2025 AND m.meeting_name = 'Italian Grand Prix' AND d.name_acronym = 'RUS' AND l.lap_number = (SELECT MAX(l2.lap_number) / 2 FROM laps l2 WHERE l2.session_key = l.session_key)
```

Answer (1 row):

| position |
| --- |
| 5 |

## pace.13 (hard): Who made up the most places on the opening lap at Monaco 2026?

*Reading:* Grid slot minus position at the end of lap 1.

```sql
SELECT d.name_acronym FROM laps l JOIN starting_grid g ON g.session_key = l.session_key AND g.driver_number = l.driver_number JOIN sessions s ON s.session_key = l.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = l.session_key AND d.driver_number = l.driver_number WHERE s.session_name = 'Race' AND m.year = 2026 AND m.meeting_name = 'Monaco Grand Prix' AND l.lap_number = 1 AND l.position IS NOT NULL ORDER BY g.position - l.position DESC, d.name_acronym LIMIT 1
```

Answer (1 row):

| name_acronym |
| --- |
| ALO |

Also accepted: the drivers named by full name or number.

## pace.14 (medium): How big was the gap from the leader to second place after 10 laps in Las Vegas 2024?

```sql
SELECT l.interval_s FROM laps l JOIN sessions s ON s.session_key = l.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2024 AND m.meeting_name = 'Las Vegas Grand Prix' AND l.lap_number = 10 AND l.position = 2
```

Answer (1 row):

| interval_s |
| --- |
| 8.071 |

## pace.15 (hard): Who was the most consistent at Monza 2023? Lowest standard deviation of lap times, ignoring lap 1 and pit laps, for drivers with at least 40 of those laps.

```sql
SELECT d.name_acronym FROM laps l JOIN sessions s ON s.session_key = l.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = l.session_key AND d.driver_number = l.driver_number WHERE s.session_name = 'Race' AND m.year = 2023 AND m.meeting_name = 'Italian Grand Prix' AND l.lap_number > 1 AND NOT l.is_pit_in_lap AND NOT l.is_pit_out_lap AND l.lap_duration IS NOT NULL GROUP BY d.name_acronym HAVING COUNT(*) >= 40 ORDER BY STDDEV_SAMP(l.lap_duration), d.name_acronym LIMIT 1
```

Answer (1 row):

| name_acronym |
| --- |
| ALB |

Also accepted: the drivers named by full name or number.

## pace.16 (hard): Did the winner of the 2025 Monaco Grand Prix also set the fastest lap?

```sql
SELECT (SELECT r.driver_number FROM session_results r WHERE r.session_key = s.session_key AND r.position = 1) = (SELECT l.driver_number FROM laps l WHERE l.session_key = s.session_key AND l.lap_duration IS NOT NULL ORDER BY l.lap_duration, l.lap_number LIMIT 1) AS winner_set_fastest_lap FROM sessions s JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2025 AND m.meeting_name = 'Monaco Grand Prix'
```

Answer (1 row):

| winner_set_fastest_lap |
| --- |
| True |

## pace.17 (medium): average lap time of the whole field at suzuka 2026 without lap 1 and pit laps, 3 decimals

```sql
SELECT ROUND(AVG(l.lap_duration), 3) AS average_lap_s FROM laps l JOIN sessions s ON s.session_key = l.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2026 AND m.meeting_name = 'Japanese Grand Prix' AND l.lap_number > 1 AND NOT l.is_pit_in_lap AND NOT l.is_pit_out_lap
```

Answer (1 row):

| average_lap_s |
| --- |
| 99.757 |

## pace.18 (easy): On which lap did Piastri set his best time at Monza 2024?

```sql
SELECT l.lap_number FROM laps l JOIN sessions s ON s.session_key = l.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = l.session_key AND d.driver_number = l.driver_number WHERE s.session_name = 'Race' AND m.year = 2024 AND m.meeting_name = 'Italian Grand Prix' AND d.name_acronym = 'PIA' AND l.lap_duration IS NOT NULL ORDER BY l.lap_duration, l.lap_number LIMIT 1
```

Answer (1 row):

| lap_number |
| --- |
| 53 |

## pace.19 (medium): Rank the teams by their quickest lap in Las Vegas 2023

```sql
SELECT d.team_name, MIN(l.lap_duration) AS best_lap_s FROM laps l JOIN sessions s ON s.session_key = l.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = l.session_key AND d.driver_number = l.driver_number WHERE s.session_name = 'Race' AND m.year = 2023 AND m.meeting_name = 'Las Vegas Grand Prix' GROUP BY d.team_name ORDER BY best_lap_s, d.team_name
```

Answer (10 rows):

| team_name | best_lap_s |
| --- | --- |
| McLaren | 95.49 |
| Red Bull Racing | 95.614 |
| Ferrari | 95.669 |
| Mercedes | 95.716 |
| Aston Martin | 96.559 |
| ... 5 more |

## pace.20 (medium): After lap 30 of the 2026 Japanese Grand Prix, who was in the top three?

```sql
SELECT l.position, d.name_acronym FROM laps l JOIN sessions s ON s.session_key = l.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = l.session_key AND d.driver_number = l.driver_number WHERE s.session_name = 'Race' AND m.year = 2026 AND m.meeting_name = 'Japanese Grand Prix' AND l.lap_number = 30 AND l.position <= 3 ORDER BY l.position
```

Answer (3 rows):

| position | name_acronym |
| --- | --- |
| 1 | ANT |
| 2 | PIA |
| 3 | HAM |

Also accepted: the drivers named by full name or number.

## pit_stops.01 (easy): how many times did hamilton stop at monaco 2025

```sql
SELECT COUNT(*) AS stops FROM pit_stops p JOIN sessions s ON s.session_key = p.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = p.session_key AND d.driver_number = p.driver_number WHERE s.session_name = 'Race' AND m.year = 2025 AND m.meeting_name = 'Monaco Grand Prix' AND d.name_acronym = 'HAM'
```

Answer (1 row):

| stops |
| --- |
| 2 |

## pit_stops.02 (medium): Who only stopped once at Monza in 2024?

```sql
SELECT d.name_acronym FROM pit_stops p JOIN sessions s ON s.session_key = p.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = p.session_key AND d.driver_number = p.driver_number WHERE s.session_name = 'Race' AND m.year = 2024 AND m.meeting_name = 'Italian Grand Prix' GROUP BY d.name_acronym HAVING COUNT(*) = 1 ORDER BY d.name_acronym
```

Answer (9 rows):

| name_acronym |
| --- |
| ALB |
| BOT |
| COL |
| LEC |
| MAG |
| ... 4 more |

Also accepted: the drivers named by full name or number.

## pit_stops.03 (medium): Longest time stationary in a single stop at Suzuka 2025 - who and how long?

```sql
SELECT d.name_acronym, p.stop_duration FROM pit_stops p JOIN sessions s ON s.session_key = p.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = p.session_key AND d.driver_number = p.driver_number WHERE s.session_name = 'Race' AND m.year = 2025 AND m.meeting_name = 'Japanese Grand Prix' AND p.stop_duration IS NOT NULL ORDER BY p.stop_duration DESC, d.name_acronym LIMIT 1
```

Answer (1 row):

| name_acronym | stop_duration |
| --- | --- |
| GAS | 4.8 |

Also accepted: the drivers named by full name or number.

## pit_stops.04 (medium): What was Ferrari's average time in the pit lane at the 2026 Italian Grand Prix? Three decimals.

*Reading:* Time in the pit lane, entry to exit (lane_duration).

```sql
SELECT ROUND(AVG(p.lane_duration), 3) AS average_lane_s FROM pit_stops p JOIN sessions s ON s.session_key = p.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = p.session_key AND d.driver_number = p.driver_number WHERE s.session_name = 'Race' AND m.year = 2026 AND m.meeting_name = 'Italian Grand Prix' AND d.team_name = 'Ferrari'
```

Answer (1 row):

| average_lane_s |
| --- |
| 1845.2 |

## pit_stops.05 (hard): Which team was quickest through the pit lane on average in Las Vegas 2024, counting teams with at least two stops?

```sql
SELECT d.team_name FROM pit_stops p JOIN sessions s ON s.session_key = p.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = p.session_key AND d.driver_number = p.driver_number WHERE s.session_name = 'Race' AND m.year = 2024 AND m.meeting_name = 'Las Vegas Grand Prix' AND p.lane_duration IS NOT NULL GROUP BY d.team_name HAVING COUNT(*) >= 2 ORDER BY AVG(p.lane_duration), d.team_name LIMIT 1
```

Answer (1 row):

| team_name |
| --- |
| Alpine |

## pit_stops.06 (medium): When was the first pit stop of the 2025 Japanese Grand Prix, and who made it?

```sql
SELECT d.name_acronym, p.lap_number FROM pit_stops p JOIN sessions s ON s.session_key = p.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = p.session_key AND d.driver_number = p.driver_number WHERE s.session_name = 'Race' AND m.year = 2025 AND m.meeting_name = 'Japanese Grand Prix' AND p.lap_number = (SELECT MIN(p2.lap_number) FROM pit_stops p2 WHERE p2.session_key = p.session_key) ORDER BY d.name_acronym
```

Answer (1 row):

| name_acronym | lap_number |
| --- | --- |
| STR | 9 |

Also accepted: the drivers named by full name or number.

## pit_stops.07 (medium): Total pit lane time for Norris at Monza 2023?

```sql
SELECT SUM(p.lane_duration) AS pit_lane_s FROM pit_stops p JOIN sessions s ON s.session_key = p.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = p.session_key AND d.driver_number = p.driver_number WHERE s.session_name = 'Race' AND m.year = 2023 AND m.meeting_name = 'Italian Grand Prix' AND d.name_acronym = 'NOR'
```

Answer (1 row):

| pit_lane_s |
| --- |
| 23.7 |

## pit_stops.08 (easy): How many stops did each team make in Monaco 2024?

```sql
SELECT d.team_name, COUNT(*) AS stops FROM pit_stops p JOIN sessions s ON s.session_key = p.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = p.session_key AND d.driver_number = p.driver_number WHERE s.session_name = 'Race' AND m.year = 2024 AND m.meeting_name = 'Monaco Grand Prix' GROUP BY d.team_name ORDER BY stops DESC, d.team_name
```

Answer (9 rows):

| team_name | stops |
| --- | --- |
| Aston Martin | 4 |
| Kick Sauber | 4 |
| Mercedes | 3 |
| Williams | 3 |
| Ferrari | 2 |
| ... 4 more |

## pit_stops.09 (medium): Which lap saw the most pit stops at the 2026 Las Vegas Grand Prix?

*Reading:* All laps tied for the most.

```sql
WITH per_lap AS (SELECT p.lap_number, COUNT(*) AS stops FROM pit_stops p JOIN sessions s ON s.session_key = p.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2026 AND m.meeting_name = 'Las Vegas Grand Prix' GROUP BY p.lap_number) SELECT lap_number FROM per_lap WHERE stops = (SELECT MAX(stops) FROM per_lap) ORDER BY lap_number
```

Answer (1 row):

| lap_number |
| --- |
| 19 |

## pit_stops.10 (hard): Did Verstappen make more pit stops than Leclerc at Suzuka in 2024?

```sql
SELECT COUNT(*) FILTER (WHERE d.name_acronym = 'VER') > COUNT(*) FILTER (WHERE d.name_acronym = 'LEC') AS more_stops FROM pit_stops p JOIN sessions s ON s.session_key = p.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = p.session_key AND d.driver_number = p.driver_number WHERE s.session_name = 'Race' AND m.year = 2024 AND m.meeting_name = 'Japanese Grand Prix'
```

Answer (1 row):

| more_stops |
| --- |
| True |

## pit_stops.11 (hard): The five quickest stationary times of the 2025 season's races, with driver and race

```sql
SELECT m.meeting_name, d.name_acronym, p.stop_duration FROM pit_stops p JOIN sessions s ON s.session_key = p.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = p.session_key AND d.driver_number = p.driver_number WHERE s.session_name = 'Race' AND m.year = 2025 AND p.stop_duration IS NOT NULL ORDER BY p.stop_duration, m.meeting_name, d.name_acronym LIMIT 5
```

Answer (5 rows):

| meeting_name | name_acronym | stop_duration |
| --- | --- | --- |
| Qatar Grand Prix | PIA | 1.8 |
| Hungarian Grand Prix | NOR | 1.9 |
| Hungarian Grand Prix | PIA | 1.9 |
| Italian Grand Prix | PIA | 1.9 |
| Abu Dhabi Grand Prix | LEC | 2 |

Also accepted: the drivers named by full name or number.

## pit_stops.12 (hard): How many pit stops were made while the safety car was out at Monaco 2025?

*Reading:* Safety car only, not the VSC.

```sql
SELECT COUNT(*) AS stops_under_sc FROM pit_stops p JOIN sessions s ON s.session_key = p.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2025 AND m.meeting_name = 'Monaco Grand Prix' AND EXISTS (SELECT 1 FROM safety_car_periods c WHERE c.session_key = p.session_key AND c.kind = 'SC' AND p.lap_number BETWEEN c.start_lap AND c.end_lap)
```

Answer (1 row):

| stops_under_sc |
| --- |
| 0 |

## pit_stops.13 (hard): Who waited longest before making their first stop at Monza 2026?

```sql
SELECT d.name_acronym FROM pit_stops p JOIN sessions s ON s.session_key = p.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = p.session_key AND d.driver_number = p.driver_number WHERE s.session_name = 'Race' AND m.year = 2026 AND m.meeting_name = 'Italian Grand Prix' GROUP BY d.name_acronym ORDER BY MIN(p.lap_number) DESC, d.name_acronym LIMIT 1
```

Answer (1 row):

| name_acronym |
| --- |
| ALB |

Also accepted: the drivers named by full name or number.

## pit_stops.14 (hard): Average number of stops per driver at the 2023 Las Vegas Grand Prix, two decimals

*Reading:* Every driver in the results, stopped or not.

```sql
SELECT ROUND((SELECT COUNT(*) FROM pit_stops p WHERE p.session_key = s.session_key)::numeric / NULLIF((SELECT COUNT(*) FROM session_results r WHERE r.session_key = s.session_key), 0), 2) AS stops_per_driver FROM sessions s JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2023 AND m.meeting_name = 'Las Vegas Grand Prix'
```

Answer (1 row):

| stops_per_driver |
| --- |
| 1.55 |

## tyres.01 (medium): What tyre did the 2023 Monaco winner start on?

*Reading:* The first stint recorded for the winner.

```sql
SELECT t.compound FROM stints t JOIN session_results r ON r.session_key = t.session_key AND r.driver_number = t.driver_number JOIN sessions s ON s.session_key = t.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2023 AND m.meeting_name = 'Monaco Grand Prix' AND r.position = 1 AND t.stint_number = (SELECT MIN(t2.stint_number) FROM stints t2 WHERE t2.session_key = t.session_key AND t2.driver_number = t.driver_number)
```

Answer (1 row):

| compound |
| --- |
| MEDIUM |

## tyres.02 (easy): How many drivers started on hards at Monza 2025?

```sql
SELECT COUNT(*) AS drivers FROM stints t JOIN sessions s ON s.session_key = t.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2025 AND m.meeting_name = 'Italian Grand Prix' AND t.stint_number = 1 AND t.compound = 'HARD'
```

Answer (1 row):

| drivers |
| --- |
| 5 |

## tyres.03 (medium): Which compounds got used at Suzuka 2026 and by how many drivers each?

```sql
SELECT t.compound, COUNT(DISTINCT t.driver_number) AS drivers FROM stints t JOIN sessions s ON s.session_key = t.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2026 AND m.meeting_name = 'Japanese Grand Prix' GROUP BY t.compound ORDER BY drivers DESC, t.compound
```

Answer (3 rows):

| compound | drivers |
| --- | --- |
| HARD | 22 |
| MEDIUM | 22 |
| SOFT | 1 |

## tyres.04 (hard): Longest run on the medium tyre in Las Vegas 2023 - who, and how many laps?

```sql
SELECT d.name_acronym, t.lap_end - t.lap_start + 1 AS laps FROM stints t JOIN sessions s ON s.session_key = t.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = t.session_key AND d.driver_number = t.driver_number WHERE s.session_name = 'Race' AND m.year = 2023 AND m.meeting_name = 'Las Vegas Grand Prix' AND t.compound = 'MEDIUM' AND t.lap_end IS NOT NULL AND t.lap_start IS NOT NULL ORDER BY laps DESC, d.name_acronym LIMIT 1
```

Answer (1 row):

| name_acronym | laps |
| --- | --- |
| BOT | 26 |

Also accepted: the drivers named by full name or number.

## tyres.05 (easy): what was russell's tyre strategy at monaco 2025

*Reading:* The compounds in stint order.

```sql
SELECT t.compound FROM stints t JOIN sessions s ON s.session_key = t.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = t.session_key AND d.driver_number = t.driver_number WHERE s.session_name = 'Race' AND m.year = 2025 AND m.meeting_name = 'Monaco Grand Prix' AND d.name_acronym = 'RUS' ORDER BY t.stint_number
```

Answer (3 rows):

| compound |
| --- |
| HARD |
| MEDIUM |
| HARD |

## tyres.06 (easy): Did anyone run inters or full wets at the 2023 Japanese Grand Prix?

```sql
SELECT COUNT(*) > 0 AS wet_tyres_used FROM stints t JOIN sessions s ON s.session_key = t.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2023 AND m.meeting_name = 'Japanese Grand Prix' AND t.compound IN ('INTERMEDIATE', 'WET')
```

Answer (1 row):

| wet_tyres_used |
| --- |
| False |

## tyres.07 (medium): How old were Leclerc's tyres when he started his second stint at Monza 2024?

```sql
SELECT t.tyre_age_at_start FROM stints t JOIN sessions s ON s.session_key = t.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = t.session_key AND d.driver_number = t.driver_number WHERE s.session_name = 'Race' AND m.year = 2024 AND m.meeting_name = 'Italian Grand Prix' AND d.name_acronym = 'LEC' AND t.stint_number = 2
```

Answer (1 row):

| tyre_age_at_start |
| --- |
| 0 |

## tyres.08 (hard): Who finished the 2026 Italian Grand Prix on softs?

*Reading:* Classified finishers whose last stint was on softs.

```sql
SELECT d.name_acronym FROM stints t JOIN session_results r ON r.session_key = t.session_key AND r.driver_number = t.driver_number JOIN sessions s ON s.session_key = t.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = t.session_key AND d.driver_number = t.driver_number WHERE s.session_name = 'Race' AND m.year = 2026 AND m.meeting_name = 'Italian Grand Prix' AND r.position IS NOT NULL AND t.compound = 'SOFT' AND t.stint_number = (SELECT MAX(t2.stint_number) FROM stints t2 WHERE t2.session_key = t.session_key AND t2.driver_number = t.driver_number) ORDER BY d.name_acronym
```

Answer (2 rows):

| name_acronym |
| --- |
| ALB |
| BOT |

Also accepted: the drivers named by full name or number.

## tyres.09 (medium): Average length of a stint on the hard tyre at Las Vegas 2025, one decimal

```sql
SELECT ROUND(AVG(t.lap_end - t.lap_start + 1), 1) AS average_laps FROM stints t JOIN sessions s ON s.session_key = t.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2025 AND m.meeting_name = 'Las Vegas Grand Prix' AND t.compound = 'HARD'
```

Answer (1 row):

| average_laps |
| --- |
| 26.2 |

## tyres.10 (hard): who got through Suzuka 2024 with the fewest tyre changes?

*Reading:* Tyre changes = stints minus one, so a change under the red flag counts; ties are all listed.

```sql
SELECT d.name_acronym, COUNT(*) - 1 AS tyre_changes FROM stints t JOIN sessions s ON s.session_key = t.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = t.session_key AND d.driver_number = t.driver_number WHERE s.session_name = 'Race' AND m.year = 2024 AND m.meeting_name = 'Japanese Grand Prix' GROUP BY d.name_acronym HAVING COUNT(*) = (SELECT MIN(c.n) FROM (SELECT COUNT(*) AS n FROM stints t2 WHERE t2.session_key = MIN(t.session_key) GROUP BY t2.driver_number) AS c) ORDER BY d.name_acronym
```

Answer (2 rows):

| name_acronym | tyre_changes |
| --- | --- |
| ALB | 0 |
| RIC | 0 |

Also accepted: the drivers named by full name or number.

## tyres.11 (medium): How many laps did Hamilton do on softs altogether at Monaco 2026?

```sql
SELECT SUM(t.lap_end - t.lap_start + 1) AS laps FROM stints t JOIN sessions s ON s.session_key = t.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = t.session_key AND d.driver_number = t.driver_number WHERE s.session_name = 'Race' AND m.year = 2026 AND m.meeting_name = 'Monaco Grand Prix' AND d.name_acronym = 'HAM' AND t.compound = 'SOFT'
```

Answer (1 row):

| laps |
| --- |
| 19 |

## tyres.12 (medium): Which team went through the most sets of mediums at Monza 2023?

*Reading:* Each stint is a set.

```sql
SELECT d.team_name FROM stints t JOIN sessions s ON s.session_key = t.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = t.session_key AND d.driver_number = t.driver_number WHERE s.session_name = 'Race' AND m.year = 2023 AND m.meeting_name = 'Italian Grand Prix' AND t.compound = 'MEDIUM' GROUP BY d.team_name ORDER BY COUNT(*) DESC, d.team_name LIMIT 1
```

Answer (1 row):

| team_name |
| --- |
| Haas F1 Team |

## tyres.13 (medium): Which compound did most of the field start the 2025 Las Vegas Grand Prix on?

*Reading:* Each driver's first stint recorded.

```sql
SELECT t.compound, COUNT(*) AS drivers FROM stints t JOIN sessions s ON s.session_key = t.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2025 AND m.meeting_name = 'Las Vegas Grand Prix' AND t.stint_number = (SELECT MIN(t2.stint_number) FROM stints t2 WHERE t2.session_key = t.session_key AND t2.driver_number = t.driver_number) GROUP BY t.compound ORDER BY drivers DESC, t.compound LIMIT 1
```

Answer (1 row):

| compound | drivers |
| --- | --- |
| MEDIUM | 14 |

## tyres.14 (hard): Most laps anyone got out of one set of softs in a 2024 race?

```sql
SELECT MAX(t.lap_end - t.lap_start + 1) AS laps FROM stints t JOIN sessions s ON s.session_key = t.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2024 AND t.compound = 'SOFT'
```

Answer (1 row):

| laps |
| --- |
| 29 |

## neutralisations.01 (easy): how many times did the safety car come out in monaco 2023

*Reading:* Full safety car only.

```sql
SELECT COUNT(*) AS safety_cars FROM safety_car_periods c JOIN sessions s ON s.session_key = c.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2023 AND m.meeting_name = 'Monaco Grand Prix' AND c.kind = 'SC'
```

Answer (1 row):

| safety_cars |
| --- |
| 0 |

## neutralisations.02 (medium): How many laps in total were run under the safety car or VSC at the 2024 Las Vegas Grand Prix?

```sql
SELECT COALESCE(SUM(c.end_lap - c.start_lap + 1), 0) AS neutralised_laps FROM safety_car_periods c JOIN sessions s ON s.session_key = c.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2024 AND m.meeting_name = 'Las Vegas Grand Prix'
```

Answer (1 row):

| neutralised_laps |
| --- |
| 0 |

## neutralisations.03 (hard): Which 2025 race had the most safety car periods?

*Reading:* All races tied for the most.

```sql
SELECT m.meeting_name FROM safety_car_periods c JOIN sessions s ON s.session_key = c.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2025 AND c.kind = 'SC' GROUP BY m.meeting_name HAVING COUNT(*) = (SELECT MAX(n) FROM (SELECT COUNT(*) AS n FROM safety_car_periods c2 JOIN sessions s2 ON s2.session_key = c2.session_key JOIN meetings m2 ON m2.meeting_key = s2.meeting_key WHERE s2.session_name = 'Race' AND m2.year = 2025 AND c2.kind = 'SC' GROUP BY m2.meeting_name) x) ORDER BY m.meeting_name
```

Answer (2 rows):

| meeting_name |
| --- |
| Australian Grand Prix |
| Dutch Grand Prix |

## neutralisations.04 (easy): Was the 2026 Monaco Grand Prix red-flagged?

```sql
SELECT COUNT(*) > 0 AS red_flag FROM race_control c JOIN sessions s ON s.session_key = c.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2026 AND m.meeting_name = 'Monaco Grand Prix' AND c.flag = 'RED'
```

Answer (1 row):

| red_flag |
| --- |
| False |

## neutralisations.05 (hard): Which 2024 races got through without a single safety car or VSC?

```sql
SELECT m.meeting_name FROM sessions s JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2024 AND NOT EXISTS (SELECT 1 FROM safety_car_periods c WHERE c.session_key = s.session_key) ORDER BY m.date_start
```

Answer (12 rows):

| meeting_name |
| --- |
| Bahrain Grand Prix |
| Japanese Grand Prix |
| Emilia Romagna Grand Prix |
| Monaco Grand Prix |
| Spanish Grand Prix |
| ... 7 more |

## neutralisations.06 (medium): How many virtual safety cars were there across all of 2023's races?

```sql
SELECT COUNT(*) AS vsc_periods FROM safety_car_periods c JOIN sessions s ON s.session_key = c.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2023 AND c.kind = 'VSC'
```

Answer (1 row):

| vsc_periods |
| --- |
| 10 |

## neutralisations.07 (hard): Of Monaco, Monza, Suzuka and Las Vegas in 2025, which race had the most laps behind a safety car or VSC?

```sql
SELECT m.meeting_name FROM safety_car_periods c JOIN sessions s ON s.session_key = c.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2025 AND m.meeting_name IN ('Monaco Grand Prix', 'Italian Grand Prix', 'Japanese Grand Prix', 'Las Vegas Grand Prix') GROUP BY m.meeting_name ORDER BY SUM(c.end_lap - c.start_lap + 1) DESC, m.meeting_name LIMIT 1
```

Answer (1 row):

| meeting_name |
| --- |
| Las Vegas Grand Prix |

## neutralisations.08 (hard): Did Verstappen pit under a safety car or VSC at the 2024 Italian Grand Prix?

```sql
SELECT COUNT(*) > 0 AS pitted_under_neutralisation FROM pit_stops p JOIN sessions s ON s.session_key = p.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = p.session_key AND d.driver_number = p.driver_number WHERE s.session_name = 'Race' AND m.year = 2024 AND m.meeting_name = 'Italian Grand Prix' AND d.name_acronym = 'VER' AND EXISTS (SELECT 1 FROM safety_car_periods c WHERE c.session_key = p.session_key AND p.lap_number BETWEEN c.start_lap AND c.end_lap)
```

Answer (1 row):

| pitted_under_neutralisation |
| --- |
| False |

## flags.01 (easy): How many blue flags were waved in total at Monaco 2025?

```sql
SELECT COUNT(*) AS blue_flags FROM race_control c JOIN sessions s ON s.session_key = c.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2025 AND m.meeting_name = 'Monaco Grand Prix' AND c.flag = 'BLUE'
```

Answer (1 row):

| blue_flags |
| --- |
| 146 |

## flags.02 (medium): Who saw the most blue flags in Las Vegas 2025?

```sql
SELECT d.name_acronym, COUNT(*) AS blue_flags FROM race_control c JOIN sessions s ON s.session_key = c.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = c.session_key AND d.driver_number = c.driver_number WHERE s.session_name = 'Race' AND m.year = 2025 AND m.meeting_name = 'Las Vegas Grand Prix' AND c.flag = 'BLUE' GROUP BY d.name_acronym ORDER BY blue_flags DESC, d.name_acronym LIMIT 1
```

Answer (1 row):

| name_acronym | blue_flags |
| --- | --- |
| ALB | 2 |

Also accepted: the drivers named by full name or number.

## flags.03 (easy): Any yellow flags on lap 1 of the 2026 Japanese Grand Prix?

```sql
SELECT COUNT(*) > 0 AS yellow_on_lap_1 FROM race_control c JOIN sessions s ON s.session_key = c.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2026 AND m.meeting_name = 'Japanese Grand Prix' AND c.lap_number = 1 AND c.flag IN ('YELLOW', 'DOUBLE YELLOW')
```

Answer (1 row):

| yellow_on_lap_1 |
| --- |
| False |

## flags.04 (medium): How many race control messages mentioned a penalty at Monza 2024?

```sql
SELECT COUNT(*) AS penalty_messages FROM race_control c JOIN sessions s ON s.session_key = c.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2024 AND m.meeting_name = 'Italian Grand Prix' AND c.message ILIKE '%penalty%'
```

Answer (1 row):

| penalty_messages |
| --- |
| 6 |

## flags.05 (medium): How many messages from race control were about investigations at the 2024 Monaco Grand Prix?

```sql
SELECT COUNT(*) AS investigation_messages FROM race_control c JOIN sessions s ON s.session_key = c.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2024 AND m.meeting_name = 'Monaco Grand Prix' AND c.message ILIKE '%investigat%'
```

Answer (1 row):

| investigation_messages |
| --- |
| 3 |

## flags.06 (medium): On how many different laps did double yellows come out in Las Vegas 2025?

```sql
SELECT COUNT(DISTINCT c.lap_number) AS laps FROM race_control c JOIN sessions s ON s.session_key = c.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2025 AND m.meeting_name = 'Las Vegas Grand Prix' AND c.flag = 'DOUBLE YELLOW'
```

Answer (1 row):

| laps |
| --- |
| 3 |

## weather.01 (easy): How hot did the track get at Monza in 2023?

```sql
SELECT MAX(w.track_temperature) AS max_track_c FROM weather w JOIN sessions s ON s.session_key = w.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2023 AND m.meeting_name = 'Italian Grand Prix'
```

Answer (1 row):

| max_track_c |
| --- |
| 44.4 |

## weather.02 (easy): Coolest air temperature during the 2024 Las Vegas race?

```sql
SELECT MIN(w.air_temperature) AS min_air_c FROM weather w JOIN sessions s ON s.session_key = w.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2024 AND m.meeting_name = 'Las Vegas Grand Prix'
```

Answer (1 row):

| min_air_c |
| --- |
| 17 |

## weather.03 (easy): was it raining at any point at suzuka 2025

```sql
SELECT BOOL_OR(w.rainfall) AS rained FROM weather w JOIN sessions s ON s.session_key = w.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2025 AND m.meeting_name = 'Japanese Grand Prix'
```

Answer (1 row):

| rained |
| --- |
| False |

## weather.04 (easy): Average humidity at Monaco 2026, to one decimal

```sql
SELECT ROUND(AVG(w.humidity), 1) AS humidity_pct FROM weather w JOIN sessions s ON s.session_key = w.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2026 AND m.meeting_name = 'Monaco Grand Prix'
```

Answer (1 row):

| humidity_pct |
| --- |
| 62.2 |

## weather.05 (medium): Which 2025 race had the hottest track?

```sql
SELECT m.meeting_name FROM weather w JOIN sessions s ON s.session_key = w.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2025 GROUP BY m.meeting_name ORDER BY MAX(w.track_temperature) DESC, m.meeting_name LIMIT 1
```

Answer (1 row):

| meeting_name |
| --- |
| Mexico City Grand Prix |

## weather.06 (medium): Which races in 2024 had some rain?

```sql
SELECT m.meeting_name FROM weather w JOIN sessions s ON s.session_key = w.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2024 GROUP BY m.meeting_name, m.date_start HAVING BOOL_OR(w.rainfall) ORDER BY m.date_start
```

Answer (5 rows):

| meeting_name |
| --- |
| Canadian Grand Prix |
| Spanish Grand Prix |
| Austrian Grand Prix |
| British Grand Prix |
| São Paulo Grand Prix |

## weather.07 (easy): Strongest wind measured during the 2023 Las Vegas Grand Prix?

```sql
SELECT MAX(w.wind_speed) AS max_wind_ms FROM weather w JOIN sessions s ON s.session_key = w.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2023 AND m.meeting_name = 'Las Vegas Grand Prix'
```

Answer (1 row):

| max_wind_ms |
| --- |
| 4.6 |

## weather.08 (hard): How much did the track temperature change from the first reading to the last at the 2026 Las Vegas Grand Prix?

*Reading:* Last reading minus first: negative means it cooled.

```sql
SELECT (SELECT w.track_temperature FROM weather w JOIN sessions s ON s.session_key = w.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2026 AND m.meeting_name = 'Las Vegas Grand Prix' ORDER BY w.date DESC LIMIT 1) - (SELECT w.track_temperature FROM weather w JOIN sessions s ON s.session_key = w.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2026 AND m.meeting_name = 'Las Vegas Grand Prix' ORDER BY w.date LIMIT 1) AS change_c
```

Answer (1 row):

| change_c |
| --- |
| -0.8 |

## season.01 (medium): Who won the most races in 2024?

```sql
SELECT d.name_acronym FROM session_results r JOIN sessions s ON s.session_key = r.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number WHERE s.session_name = 'Race' AND m.year = 2024 AND r.position = 1 GROUP BY d.name_acronym ORDER BY COUNT(*) DESC, d.name_acronym LIMIT 1
```

Answer (1 row):

| name_acronym |
| --- |
| VER |

Also accepted: the drivers named by full name or number.

## season.02 (medium): How many different drivers won a race in 2025?

```sql
SELECT COUNT(DISTINCT d.name_acronym) AS winners FROM session_results r JOIN sessions s ON s.session_key = r.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number WHERE s.session_name = 'Race' AND m.year = 2025 AND r.position = 1
```

Answer (1 row):

| winners |
| --- |
| 4 |

## season.03 (medium): Which team won the most Grands Prix in 2023?

```sql
SELECT d.team_name FROM session_results r JOIN sessions s ON s.session_key = r.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number WHERE s.session_name = 'Race' AND m.year = 2023 AND r.position = 1 GROUP BY d.team_name ORDER BY COUNT(*) DESC, d.team_name LIMIT 1
```

Answer (1 row):

| team_name |
| --- |
| Red Bull Racing |

## season.04 (medium): Top five drivers on Grand Prix points in 2026

*Reading:* Race points only (no sprints).

```sql
SELECT d.name_acronym, SUM(r.points) AS points FROM session_results r JOIN sessions s ON s.session_key = r.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number WHERE s.session_name = 'Race' AND m.year = 2026 GROUP BY d.name_acronym ORDER BY points DESC, d.name_acronym LIMIT 5
```

Answer (5 rows):

| name_acronym | points |
| --- | --- |
| ANT | 411 |
| VER | 321 |
| RUS | 260 |
| HAM | 256 |
| NOR | 251 |

Also accepted: the drivers named by full name or number.

## season.05 (easy): how many podiums did lewis get in 2024

```sql
SELECT COUNT(*) AS podiums FROM session_results r JOIN sessions s ON s.session_key = r.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number WHERE s.session_name = 'Race' AND m.year = 2024 AND d.name_acronym = 'HAM' AND r.position <= 3
```

Answer (1 row):

| podiums |
| --- |
| 5 |

## season.06 (medium): How many times did Norris start a 2025 race from pole?

```sql
SELECT COUNT(*) AS poles FROM starting_grid g JOIN sessions s ON s.session_key = g.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = g.session_key AND d.driver_number = g.driver_number WHERE s.session_name = 'Race' AND m.year = 2025 AND d.name_acronym = 'NOR' AND g.position = 1
```

Answer (1 row):

| poles |
| --- |
| 7 |

## season.07 (hard): Who scored points in the most races of 2023?

*Reading:* Grands Prix only (not sprints); ties are all listed.

```sql
SELECT d.name_acronym, COUNT(DISTINCT r.session_key) AS races_in_points FROM session_results r JOIN sessions s ON s.session_key = r.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number WHERE s.session_name = 'Race' AND m.year = 2023 AND r.points > 0 GROUP BY d.name_acronym HAVING COUNT(DISTINCT r.session_key) = (SELECT MAX(c.n) FROM (SELECT COUNT(DISTINCT r2.session_key) AS n FROM session_results r2 JOIN sessions s2 ON s2.session_key = r2.session_key JOIN meetings m2 ON m2.meeting_key = s2.meeting_key JOIN session_drivers d2 ON d2.session_key = r2.session_key AND d2.driver_number = r2.driver_number WHERE s2.session_name = 'Race' AND m2.year = 2023 AND r2.points > 0 GROUP BY d2.name_acronym) AS c) ORDER BY d.name_acronym
```

Answer (1 row):

| name_acronym | races_in_points |
| --- | --- |
| VER | 21 |

Also accepted: the drivers named by full name or number.

## season.08 (hard): Which drivers won from pole in 2024, and how many times?

```sql
SELECT d.name_acronym, COUNT(*) AS wins_from_pole FROM session_results r JOIN starting_grid g ON g.session_key = r.session_key AND g.driver_number = r.driver_number JOIN sessions s ON s.session_key = r.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number WHERE s.session_name = 'Race' AND m.year = 2024 AND r.position = 1 AND g.position = 1 GROUP BY d.name_acronym ORDER BY wins_from_pole DESC, d.name_acronym
```

Answer (5 rows):

| name_acronym | wins_from_pole |
| --- | --- |
| VER | 5 |
| NOR | 3 |
| LEC | 1 |
| RUS | 1 |
| SAI | 1 |

Also accepted: the drivers named by full name or number.

## season.09 (hard): What was the average winning margin in 2025, in seconds to three decimals?

*Reading:* Second place's gap to the winner, over the races where it is recorded.

```sql
SELECT ROUND(AVG(r.gap_to_leader_s), 3) AS average_margin_s FROM session_results r JOIN sessions s ON s.session_key = r.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2025 AND r.position = 2
```

Answer (1 row):

| average_margin_s |
| --- |
| 8.08 |

## season.10 (easy): How many DNFs did Williams have over the 2026 season?

```sql
SELECT COUNT(*) AS dnfs FROM session_results r JOIN sessions s ON s.session_key = r.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number WHERE s.session_name = 'Race' AND m.year = 2026 AND d.team_name = 'Williams' AND r.dnf
```

Answer (1 row):

| dnfs |
| --- |
| 9 |

## season.11 (medium): Which 2024 race had the most retirements?

```sql
SELECT m.meeting_name FROM session_results r JOIN sessions s ON s.session_key = r.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2024 AND r.dnf GROUP BY m.meeting_name ORDER BY COUNT(*) DESC, m.meeting_name LIMIT 1
```

Answer (1 row):

| meeting_name |
| --- |
| Canadian Grand Prix |

## season.12 (hard): What's the furthest back on the grid anyone won from in 2023?

```sql
SELECT MAX(g.position) AS grid FROM session_results r JOIN starting_grid g ON g.session_key = r.session_key AND g.driver_number = r.driver_number JOIN sessions s ON s.session_key = r.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2023 AND r.position = 1
```

Answer (1 row):

| grid |
| --- |
| 9 |

## season.13 (hard): What share of 2025 races were won from pole? Percent, one decimal.

```sql
SELECT ROUND(100.0 * COUNT(*) FILTER (WHERE g.position = 1) / NULLIF(COUNT(*), 0), 1) AS pct_from_pole FROM session_results r JOIN starting_grid g ON g.session_key = r.session_key AND g.driver_number = r.driver_number JOIN sessions s ON s.session_key = r.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2025 AND r.position = 1
```

Answer (1 row):

| pct_from_pole |
| --- |
| 66.7 |

## season.14 (hard): Which drivers raced for more than one team in 2024?

```sql
SELECT d.name_acronym FROM session_drivers d JOIN sessions s ON s.session_key = d.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2024 GROUP BY d.name_acronym HAVING COUNT(DISTINCT d.team_name) > 1 ORDER BY d.name_acronym
```

Answer (1 row):

| name_acronym |
| --- |
| BEA |

Also accepted: the drivers named by full name.

## season.15 (hard): Ferrari's average points per race in 2026, two decimals

```sql
SELECT ROUND(SUM(r.points) / NULLIF(COUNT(DISTINCT r.session_key), 0), 2) AS points_per_race FROM session_results r JOIN sessions s ON s.session_key = r.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number WHERE s.session_name = 'Race' AND m.year = 2026 AND d.team_name = 'Ferrari'
```

Answer (1 row):

| points_per_race |
| --- |
| 21.04 |

## season.16 (easy): Which races did Mercedes win in 2025?

```sql
SELECT m.meeting_name FROM session_results r JOIN sessions s ON s.session_key = r.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number WHERE s.session_name = 'Race' AND m.year = 2025 AND d.team_name = 'Mercedes' AND r.position = 1 ORDER BY m.date_start
```

Answer (2 rows):

| meeting_name |
| --- |
| Canadian Grand Prix |
| Singapore Grand Prix |

## season.17 (medium): In 2023, how many races were won by someone other than Verstappen?

```sql
SELECT COUNT(*) AS races FROM session_results r JOIN sessions s ON s.session_key = r.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number WHERE s.session_name = 'Race' AND m.year = 2023 AND r.position = 1 AND d.name_acronym <> 'VER'
```

Answer (1 row):

| races |
| --- |
| 3 |

## season.18 (hard): Who set the most fastest laps across the 2024 races?

*Reading:* One fastest lap per race; all drivers tied for the most.

```sql
WITH fastest AS (SELECT DISTINCT ON (l.session_key) l.session_key, l.driver_number FROM laps l JOIN sessions s ON s.session_key = l.session_key JOIN meetings m ON m.meeting_key = s.meeting_key WHERE s.session_name = 'Race' AND m.year = 2024 AND l.lap_duration IS NOT NULL ORDER BY l.session_key, l.lap_duration, l.lap_number) SELECT d.name_acronym FROM fastest f JOIN session_drivers d ON d.session_key = f.session_key AND d.driver_number = f.driver_number GROUP BY d.name_acronym HAVING COUNT(*) = (SELECT MAX(n) FROM (SELECT COUNT(*) AS n FROM fastest GROUP BY driver_number) x) ORDER BY d.name_acronym
```

Answer (1 row):

| name_acronym |
| --- |
| NOR |

Also accepted: the drivers named by number or number.

## season.19 (medium): Which team scored the fewest points in 2025's races?

```sql
SELECT d.team_name FROM session_results r JOIN sessions s ON s.session_key = r.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number WHERE s.session_name = 'Race' AND m.year = 2025 GROUP BY d.team_name ORDER BY SUM(r.points), d.team_name LIMIT 1
```

Answer (1 row):

| team_name |
| --- |
| Alpine |

## season.20 (medium): Leclerc against Sainz on race points in 2024

```sql
SELECT d.name_acronym, SUM(r.points) AS points FROM session_results r JOIN sessions s ON s.session_key = r.session_key JOIN meetings m ON m.meeting_key = s.meeting_key JOIN session_drivers d ON d.session_key = r.session_key AND d.driver_number = r.driver_number WHERE s.session_name = 'Race' AND m.year = 2024 AND d.name_acronym IN ('LEC', 'SAI') GROUP BY d.name_acronym ORDER BY d.name_acronym
```

Answer (2 rows):

| name_acronym | points |
| --- | --- |
| LEC | 327 |
| SAI | 262 |

Also accepted: the drivers named by full name or number.
