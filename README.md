# cron

Pure-Blood 5-field cron expression parser and UTC schedule calculator.

- `caps: []` — no clock, no filesystem, no FFI. Callers pass UTC epoch seconds.
- Vixie cron day rule (union when both day fields are restricted).
- Proleptic Gregorian calendar math for the full `i64` epoch-second range, including negative epochs.
- Structured parse errors with `std.Show`; canonical expression output that round-trips.
- Forward and backward search, plus bounded upcoming lists.

## Install

```blood
deps: [
    Dep { name: "cron", source: .Git { url: "https://github.com/MRX-72/blood-cron.git", tag: "v0.1.0" } }
]
```

Or: `blood pkg add github:MRX-72/blood-cron@v0.1.0 --name cron`, then `blood pkg lock`.
(`--name cron` is needed because the repository name is not a valid package name.)

## API

| Item | Signature |
| --- | --- |
| `cron.parse` | `(expr: str) -> Schedule fails { Error }` |
| `cron.Schedule.matches` | `(s: Schedule, dt: std.time.DateTime) -> bool` |
| `cron.Schedule.matches_at` | `(s: Schedule, epoch: i64) -> bool` |
| `cron.Schedule.is_impossible` | `(s: Schedule) -> bool` |
| `cron.Schedule.next_after` | `(s: Schedule, after: i64) -> Option<i64>` |
| `cron.Schedule.previous_before` | `(s: Schedule, before: i64) -> Option<i64>` |
| `cron.Schedule.upcoming` | `(s: Schedule, after: i64, count: u64) -> Vec<i64>` |
| `Schedule` traits | `std.Eq`, `std.Hash`, `Copy`, `std.Show` (canonical 5-field string; `parse(show(s))? == s`) |
| `cron.Error` | `{ kind: ErrorKind, field: Field, at: u64 }` (`Eq`, `Show`, `Copy`) |
| `cron.ErrorKind` | `FieldCount`, `Syntax`, `UnknownName`, `OutOfRange`, `ReversedRange`, `StepZero` |
| `cron.Field` | `Expression`, `Minute`, `Hour`, `DayOfMonth`, `Month`, `DayOfWeek` |

`Error.at` is the zero-based byte offset of the offending byte or sub-token (an
out-of-range atom, a stray `/` or `-`, an empty list item, or for `FieldCount` the extra
token start or the input length when fewer than five fields are present).

## Example

```blood
let s: cron.Schedule = cron.parse("*/15 2 * * MON-FRI")?
let now: i64 = 1_709_267_400i64 // 2024-03-01 04:30:00 UTC
let next: Option<i64> = s.next_after(now) // Option.Some(1709517600) = 2024-03-04 02:00:00 UTC
let hit: bool = s.matches_at(1_709_517_600i64) // true = 2024-03-04 02:00:00 UTC
let slots: Vec<i64> = s.upcoming(now, 3u64)
// [1709517600, 1709518500, 1709519400] = 02:00, 02:15, 02:30 UTC
let before: Option<i64> = s.previous_before(now) // Option.Some(1709261100) = 2024-03-01 02:45:00 UTC
let text: str = std.text.show(s) // "0,15,30,45 2 * * 1-5"
assert cron.parse(text)? == s
```

## Grammar

```ebnf
expr  = field, ws, field, ws, field, ws, field, ws, field ;
field = item, { ",", item } ;
item  = "*", [ "/", step ]
      | atom, "-", atom, [ "/", step ]
      | atom ;
atom  = digits | month-name | weekday-name ;
step  = digits ;                    (* value must be > 0 *)
ws    = ( " " | "\t" | "\r" | "\n" )+ ;
```

- Leading and trailing whitespace is ignored.
- `a/step` is not part of the grammar and fails with `ErrorKind.Syntax` at the `/`.
- Names are allowed only in the month and day-of-week fields, anywhere a number is allowed.
  Unknown names fail with `ErrorKind.UnknownName`.
- Numeric atoms saturate while parsing; an atom outside its field range fails with
  `ErrorKind.OutOfRange`. A step whose digits exceed `std.u64.MAX` also fails with
  `ErrorKind.OutOfRange` at the first step digit. The largest step, `18446744073709551615`,
  is valid and selects only the range start (like any step larger than the range).

### Fields and ranges

| Field | Range | Names |
| --- | --- | --- |
| minute | `0..59` | — |
| hour | `0..23` | — |
| day-of-month | `1..31` | — |
| month | `1..12` | `JAN`..`DEC` |
| day-of-week | `0..7` | `SUN`..`SAT` |

Month and weekday names are matched case-insensitively. Day-of-week `7` is Sunday,
the same as `0` (`5-7` is Friday through Sunday). A range must not be reversed
(`ErrorKind.ReversedRange`).

### Errors

| Kind | When | Example (`at`) |
| --- | --- | --- |
| `FieldCount` | not exactly five fields; offset is the extra token or input length | `* * * *` (7), `* * * * * *` (10) |
| `Syntax` | empty list item, stray character, empty range bound, step on a single value, bad step digits | `1,,2 * * * *` (2), `5/10 * * * *` (1) |
| `UnknownName` | month/weekday name not in the name table | `0 0 * FOO *` (6) |
| `OutOfRange` | number outside the field's range, or step digits overflow `u64` | `60 * * * *` (0), `*/18446744073709551616 * * * *` (2) |
| `ReversedRange` | range start greater than range end | `5-1 * * * *` (0) |
| `StepZero` | step is `0` | `*/0 * * * *` (2) |

## Semantics

- Day rule follows Vixie cron: a day field is *starred* when its first byte is `*`
  (`*`, `*/2`, ...). If neither day field is starred, the day matches when **either**
  field matches. Otherwise **both** must match. The month field always ANDs.
- Matching is at minute resolution in UTC. `matches_at(epoch)` is true for every second
  inside a matching minute. `matches(dt)` checks the civil fields of a
  `std.time.DateTime` (`date`, `time.hour`, `time.minute`), ignores seconds and
  nanoseconds, and treats the value as UTC wall time because `DateTime` has no time zone.
- `next_after(after)` returns the start second (a multiple of 60) of the first matching
  minute strictly after `after`. `previous_before(before)` returns the last matching
  minute start strictly before `before`. Both search at most one full 400-year Gregorian
  cycle plus one day (146,098 days), and stop early when the day leaves the range whose
  start seconds fit in `i64`.
- `is_impossible(s)` is `true` when no calendar date can ever match. With both day fields
  restricted (union rule) every allowed month contains every weekday, so the result is
  `false`. Otherwise days 1..29 exist in every month in some year, day 30 needs a month
  with at least 30 days, and day 31 needs a 31-day month.
- Impossible dates such as `0 0 31 2 *` parse without error and return `Option.None`
  from `next_after`, `previous_before`, and (as an empty `Vec`) `upcoming`. These calls
  return `Option.None` in O(1). Satisfiable schedules also return `Option.None` at the
  `i64` boundaries when the neighbouring match would fall outside `i64`.
- `upcoming(after, count)` calls `next_after` up to `count` times and stops early on
  `Option.None`. Values are strictly increasing, multiples of 60, and match the schedule.
- `parse` stores the starred flags: `*/10` in day-of-month and `1,11,21,31` match the
  same days but are not equal schedules, because they differ when the weekday field is
  restricted. `std.Show` keeps that distinction: a starred day field always starts with
  `*`, a non-starred day field is always a range list.
- Canonical `Show` output uses numbers and sorted runs (`9-17`, `1,3,5`), always five
  single-space separated fields. Month and weekday names normalize to numbers.

## Not supported

This package implements the classic 5-field grammar only. It deliberately rejects or
omits: `@yearly`/`@daily` presets, seconds fields, `L`, `W`, `#`, and `?` tokens,
`a/step` forms, and timezone or DST handling. Callers convert local time to UTC epoch
seconds and pass them in.

## Tests

`blood test` runs 28 tests:

- `cron_tests.blood`: calendar anchors, syntax and whitespace, names, typed errors and
  offsets (including step overflow), `Show` output, UTC matching, `DateTime` matching,
  next-run vectors (union, AND, leap days, 2100 non-leap, negative epochs, `i64` extremes
  and day-bound stops), `is_impossible` checked against search over every day-field
  combination, `upcoming`, `previous_before`, `Schedule` as a `Map` key, independent
  `std.time` agreement tests for civil dates, weekdays, and leap days, extreme-day
  conversion round-trips, and the README example values.
- `cron_tests.blood` properties with `pkg/verify` (test-only dependency): `next_after`
  returns the earliest matching minute, `previous_before` returns the latest matching
  minute, and `show` round-trips through `parse`.
- `oracle_vectors_tests.blood`: differential vectors for 43 expressions (23 curated edge cases
  plus 20 seeded random expressions) over timestamps in 1900..2200 and negative epochs.
  They check `matches_at`, `next_after`, `previous_before`, and `Show` round-trip against
  an independent Python `datetime` oracle:

  ```sh
  python3 tools/gen_oracle_vectors.py
  ```

## Provenance

Built for anomalyco/blood issue #7500. Vixie day semantics and name tables mirror
`pkg/schedule/cron.blood` in anomalyco/blood (MIT, Copyright (c) 2026 Anomaly).
See [LICENSE](LICENSE).
