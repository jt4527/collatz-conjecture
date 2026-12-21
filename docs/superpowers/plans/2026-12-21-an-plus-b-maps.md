# Generalised an+b maps (3n-1 control) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let collatzlab run any map n -> an+b (validated for 3n+1 and 3n-1), record which cycle each orbit ends in, and compare glide-tail model fits and cycle basins between 3n+1 and 3n-1.

**Architecture:** A new `collatzlab/maps.py` holds the map type, parsing and cycle discovery. The engine, storage, runner, CLI and model code take an optional `amap` argument whose default is 3n+1, so every existing call path is unchanged. Non-standard maps write to their own database with a sparse `cycle_starts` table; two new report sections read it.

**Tech Stack:** Python standard library only (sqlite3, array, unittest). Tests run with `python3 -m unittest`.

**Spec:** `docs/superpowers/specs/2026-12-21-an-plus-b-maps-design.md`

## Global Constraints

- Default map is `3n+1`; with no `--map` flag every command, result and file must behave exactly as before. All existing tests pass unchanged.
- The existing `collatz_lab.db` (186 GB) is never written to by this work, and its schema is never altered (no new tables, no new columns).
- Non-default maps default to the database `/mnt/data/collatzDatabase/collatz_<map>.db` (e.g. `collatz_3n-1.db`); `--db` overrides.
- Valid maps: `a` odd and >= 1, `b` odd (so av+b is even for odd v). Anything else is rejected with a clear error.
- `cycle` of a result = the smallest member of the cycle the orbit ends in (1 for 3n+1; 1, 5 or 17 for 3n-1).
- `steps` = steps until the orbit reaches its cycle's smallest member (for 3n+1 this is exactly today's total stopping time).
- No GPU kernel changes; no divergence handling beyond the existing guard.
- 3n+1 engine throughput (`collatzlab bench`) must not drop by more than 5%.

## Review Focus

1. Pointing `--map 3n-1` at the existing 3n+1 database (or `resume` on the 3n-1 database without `--map`) must refuse with a message naming both maps, writing nothing (test in Task 3 and Task 4).
2. Malformed or invalid map strings (`3n+2`, `4n+1`, `n+1`, `3n`, `abc`) must raise a clear `ValueError` (test in Task 1).
3. Starts whose orbit never drops below the start (the cycle minima 5 and 17 under 3n-1) must be resolved with `glide=None`, not counted as guard hits, and must not hang any model loop (tests in Task 2 and Task 5).
4. A cycle the engine did not know at start-up must be discovered and recorded, not logged as a guard hit (test in Task 2).
5. Parallel runs (`--workers`) must write the same rows, including cycle rows, as serial runs (test in Task 3).

---

### Task 1: Map type, parsing and cycle discovery

**Files:**
- Create: `collatzlab/maps.py`
- Test: `tests/test_maps.py`

**Interfaces:**
- Produces:
  - `class AffineMap(NamedTuple): a: int; b: int` with property `name -> str` ("3n+1", "3n-1", "5n+1") and method `step(v: int) -> int` (v/2 if even, a*v+b if odd).
  - `STANDARD = AffineMap(3, 1)`; `MINUS = AffineMap(3, -1)`.
  - `parse_map(text: str) -> AffineMap` accepting `"<a>n+<b>"` / `"<a>n-<b>"` (whitespace ignored, `a` may be omitted meaning 1).
  - `find_cycles(m: AffineMap, search_to: int = 1000, max_steps: int = 100_000) -> List[Tuple[int, ...]]`: every cycle reached from starts 1..search_to; each cycle as a tuple beginning at its minimum, in orbit order; list sorted by minimum.
  - `cycle_from(m: AffineMap, v: int, max_steps: int) -> Optional[Tuple[int, ...]]`: if the orbit of v is eventually periodic within max_steps, the cycle tuple (min first); else None. Use Brent's algorithm.
  - `default_db(m: AffineMap) -> str`: `"collatz_lab.db"` for STANDARD, else `"/mnt/data/collatzDatabase/collatz_" + m.name + ".db"`.

- [ ] **Step 1: Write the failing tests** in `tests/test_maps.py` (unittest style, same sys.path header as `tests/test_engine.py`):
  - `test_parse_roundtrip`: `parse_map("3n+1") == STANDARD`, `parse_map(" 3n - 1 ") == MINUS`, `parse_map("5n+1").name == "5n+1"`, `parse_map("n+1") == AffineMap(1, 1)`.
  - `test_parse_rejects`: each of `"3n+2"`, `"4n+1"`, `"3n"`, `"abc"`, `"0n+1"`, `"-3n+1"` raises `ValueError`.
  - `test_step`: `MINUS.step(7) == 20`, `MINUS.step(20) == 10`, `STANDARD.step(7) == 22`.
  - `test_cycles_standard`: `find_cycles(STANDARD) == [(1, 4, 2)]`.
  - `test_cycles_minus`: `find_cycles(MINUS) == [(1, 2), (5, 14, 7, 20, 10), (17, 50, 25, 74, 37, 110, 55, 164, 82, 41, 122, 61, 182, 91, 272, 136, 68, 34)]`.
  - `test_cycle_from`: `cycle_from(MINUS, 7, 1000) == (5, 14, 7, 20, 10)`; `cycle_from(STANDARD, 27, 1000) == (1, 4, 2)`; `cycle_from(STANDARD, 27, 10) is None`.
  - `test_default_db`: `default_db(STANDARD) == "collatz_lab.db"`; `default_db(MINUS) == "/mnt/data/collatzDatabase/collatz_3n-1.db"`.

- [ ] **Step 2: Run to verify they fail**
  Run: `python3 -m unittest tests.test_maps -v`
  Expected: ImportError / ModuleNotFoundError for `collatzlab.maps`.

- [ ] **Step 3: Implement `collatzlab/maps.py`** with the interfaces above. Parse with one regex `^(\d*)n([+-])(\d+)$` after removing whitespace.

- [ ] **Step 4: Run to verify they pass**
  Run: `python3 -m unittest tests.test_maps -v` - Expected: all OK.

- [ ] **Step 5: Commit**
  `git add collatzlab/maps.py tests/test_maps.py && git commit -m "maps: AffineMap, parsing, cycle discovery"`

---

### Task 2: Engine runs any map and records the cycle reached

**Files:**
- Modify: `collatzlab/engine.py`
- Test: `tests/test_engine_maps.py`

**Interfaces:**
- Consumes: `AffineMap`, `STANDARD`, `find_cycles`, `cycle_from` from Task 1.
- Produces:
  - `CollatzResult` gains a final field `cycle: int = 1` (default keeps all existing positional constructions valid).
  - `CollatzEngine(cache_bound=1 << 22, max_steps=None, amap: AffineMap = STANDARD, cycle_search: int = 1000)`; attributes `engine.amap`, `engine.cycles: Dict[int, Tuple[int, ...]]` (min -> cycle), `engine.new_cycles: List[Tuple[int, ...]]` (cycles discovered during compute, in discovery order).
  - `walk(start, max_steps=None, amap=STANDARD)` stops at the minimum of the cycle reached.

Rules (from the spec, decided here):
- An orbit terminates when it reaches the minimum of a known cycle; `steps`, `peak`, `odd_steps` count up to that point. For 3n+1 this is identical to today.
- A start that *is* a cycle minimum: `steps=0`, `peak=start`, `glide = 0 if start == 1 else None`, `resolved=True`, `cycle=start`.
- `glide=None` with `resolved=True` means the orbit never went below its start (possible only for maps with non-trivial cycles).
- The tail cache gains a fourth-array companion `cycle_cache` (array "I") so composed tails carry their cycle.
- On reaching `max_steps`, call `cycle_from(amap, v, max_steps)`; if it returns a cycle not in `engine.cycles`, register it, append to `engine.new_cycles`, and recompute this start from scratch (result is resolved). Otherwise return the guard result as today.
- If `amap != STANDARD` and `max_steps` is None, use `max_steps = 100_000` (an unknown cycle must never loop forever).

- [ ] **Step 1: Write the failing tests** in `tests/test_engine_maps.py`, using a naive reference `naive_map(n, amap)` (plain loop until v equals the min of `cycle_from(amap, n, 10_000)`, tracking steps/peak/odd/glide/cycle):
  - `test_standard_unchanged`: for n in 1..20000, `CollatzEngine().compute(n) == CollatzEngine(amap=STANDARD).compute(n)` and `.cycle == 1`.
  - `test_minus_matches_naive`: for n in 1..20000, `CollatzEngine(amap=MINUS).compute(n)` matches `naive_map(n, MINUS)` on steps, peak, peak_index, odd_steps, glide, cycle.
  - `test_minus_known_values`: compute(7) -> cycle 5, steps 3, glide 3; compute(5) -> steps 0, glide None, resolved True, cycle 5; compute(17) -> glide None, cycle 17; compute(1) -> glide 0, cycle 1.
  - `test_minus_cycle_shares_small`: over n in 1..1000, every cycle value is in {1, 5, 17} and each occurs at least once.
  - `test_discovers_unknown_cycle`: `e = CollatzEngine(amap=MINUS, cycle_search=1, max_steps=1000)`; `r = e.compute(7)`; `r.resolved and r.cycle == 5 and e.new_cycles == [(5, 14, 7, 20, 10)]`.
  - `test_walk_minus`: `list(walk(7, amap=MINUS)) == [7, 20, 10, 5]`.

- [ ] **Step 2: Run to verify they fail**
  Run: `python3 -m unittest tests.test_engine_maps -v` - Expected: TypeError on `amap` keyword.

- [ ] **Step 3: Implement** the interfaces and rules above in `collatzlab/engine.py`. Keep the 3n+1 hot path cheap: hoist `a, b` and the frozenset of cycle minima into locals; test `v in mins` in place of `v == 1`.

- [ ] **Step 4: Run new and existing engine tests**
  Run: `python3 -m unittest tests.test_engine_maps tests.test_engine -v` - Expected: all OK.

- [ ] **Step 5: Check 3n+1 speed**
  Run `python3 -m collatzlab bench` on `git stash`-ed code and on the new code; Expected: new rate >= 95% of old. Record both numbers in the commit message.

- [ ] **Step 6: Commit**
  `git add collatzlab/engine.py tests/test_engine_maps.py && git commit -m "engine: any an+b map, cycle field, runtime cycle discovery (bench: old X/s, new Y/s)"`

---

### Task 3: Storage and runner for non-standard maps

**Files:**
- Modify: `collatzlab/storage.py`, `collatzlab/runner.py`
- Test: `tests/test_storage_maps.py`

**Interfaces:**
- Consumes: Task 1 `AffineMap`, `STANDARD`; Task 2 `CollatzEngine(amap=...)`, `CollatzResult.cycle`, `engine.new_cycles`.
- Produces:
  - `open_db(path, *, read_only=False, amap: AffineMap = STANDARD)`. For `amap != STANDARD` (and not read-only) also creates `cycle_starts (start INTEGER PRIMARY KEY, cycle INTEGER NOT NULL)` and sets `meta.map = amap.name` if absent. In all modes, if `meta.map` exists (absent = "3n+1") and differs from `amap.name`, raise `MapMismatchError(ValueError)` whose message names both maps. For `amap == STANDARD` no schema statement beyond today's runs.
  - `open_db_read(path, amap: AffineMap = STANDARD)` performs the same mismatch check.
  - `db_map(conn) -> str` returns `meta.map` or `"3n+1"`.
  - `BatchWriter.add_cycle(start: int, cycle: int)`; `flush` writes buffered cycle rows in the same transaction.
  - `run_range(..., amap: AffineMap = STANDARD)` and `run_range_parallel(..., amap=STANDARD)`: write a `cycle_starts` row for every result with `cycle != 1`; summary dict gains `"cycles": Dict[int, int]` (cycle -> count, including 1) and `"new_cycles": List[Tuple[int, ...]]`; new cycles are also appended to `meta.cycles_discovered` (JSON list).
  - Worker task tuple becomes `(lo, hi, cache_bound, max_steps, a, b)`; worker rows gain a trailing cycle value that the writer splits off.

- [ ] **Step 1: Write the failing tests** in `tests/test_storage_maps.py` (temp directory per test):
  - `test_minus_db_has_cycle_table_and_meta`: open with MINUS; table `cycle_starts` exists; `db_map(conn) == "3n-1"`.
  - `test_standard_open_adds_no_table`: open a fresh db with STANDARD; `cycle_starts` does not exist; `meta` has no `map` key.
  - `test_mismatch_refused`: create with STANDARD, insert one row; reopening with MINUS raises `MapMismatchError` and `"3n+1"`, `"3n-1"` are in the message; the db's tables and row count are unchanged. Also MINUS db reopened with STANDARD raises.
  - `test_run_range_minus`: `run_range(conn, 1, 2000, amap=MINUS, progress=False)`; for every n in 1..2000 the stored cycle (cycle_starts row, or 1 if absent) equals `CollatzEngine(amap=MINUS).compute(n).cycle`; summary `cycles` sums to 2000.
  - `test_parallel_matches_serial_minus`: serial and `run_range_parallel(..., workers=2, chunk_size=500, amap=MINUS)` over 1..5000 give identical `sequences` and `cycle_starts` contents.
  - `test_standard_run_unchanged`: `run_range` over 1..2000 with defaults writes the same `sequences` rows as before (compare to an engine-computed expectation) and no cycle table.

- [ ] **Step 2: Run to verify they fail**
  Run: `python3 -m unittest tests.test_storage_maps -v` - Expected: TypeError on `amap`.

- [ ] **Step 3: Implement** in `storage.py` and `runner.py` per the interfaces.

- [ ] **Step 4: Run new and existing storage/runner tests**
  Run: `python3 -m unittest tests.test_storage_maps tests.test_storage_runner tests.test_distributed -v` - Expected: all OK.

- [ ] **Step 5: Commit**
  `git add collatzlab/storage.py collatzlab/runner.py tests/test_storage_maps.py && git commit -m "storage/runner: per-map databases, cycle_starts, mismatch guard"`

---

### Task 4: `--map` on the CLI

**Files:**
- Modify: `collatzlab/cli.py`
- Test: `tests/test_cli_maps.py`

**Interfaces:**
- Consumes: Tasks 1-3 (`parse_map`, `default_db`, `open_db(amap=)`, `open_db_read(amap=)`, `run_range(amap=)`, `run_range_parallel(amap=)`, `CollatzEngine(amap=)`, `MapMismatchError`).
- Produces: `--map MAP` (default `"3n+1"`) on `run`, `resume`, `status`, `trajectory`, `stats`, `report`. `--db` default becomes `None` on those six parsers, resolved by `_resolve_db(args) -> str` = `args.db or default_db(parse_map(args.map))`. Sampled sections receive an engine built with the map. `MapMismatchError` and invalid maps print `error: <message>` to stderr and exit with status 2. `status` on a non-standard db adds lines `map: 3n-1` and one `cycle <min>: <count> starts (<share>%)` line per cycle (cycle 1 count = rows minus cycle_starts rows).

- [ ] **Step 1: Write the failing tests** in `tests/test_cli_maps.py`, invoking `cli.main([...])` with `--db` in a temp dir:
  - `test_run_and_status_minus`: `run --map 3n-1 --start 1 --end 3000 --db X` returns 0; `status --map 3n-1 --db X` output contains `map: 3n-1`, `cycle 5:` and `cycle 17:`.
  - `test_default_db_for_minus`: `_resolve_db` on parsed `run --map 3n-1 --end 10` returns `/mnt/data/collatzDatabase/collatz_3n-1.db` (assert the string only; do not write there).
  - `test_default_db_standard`: `_resolve_db` with no `--map` returns `collatz_lab.db`.
  - `test_mismatch_exit_code`: run `--map 3n-1` into X, then `resume --end 4000 --db X` (no `--map`) returns 2 and stderr contains `3n-1`.
  - `test_bad_map_exit_code`: `run --map 3n+2 --end 10 --db X` returns 2.
  - `test_trajectory_minus`: `trajectory 7 --map 3n-1 --db X` output contains `5`.

- [ ] **Step 2: Run to verify they fail**
  Run: `python3 -m unittest tests.test_cli_maps -v` - Expected: argparse error "unrecognized arguments: --map".

- [ ] **Step 3: Implement** per the interfaces.

- [ ] **Step 4: Run new and existing CLI tests**
  Run: `python3 -m unittest tests.test_cli_maps tests.test_stats_cli -v` - Expected: all OK.

- [ ] **Step 5: Commit**
  `git add collatzlab/cli.py tests/test_cli_maps.py && git commit -m "cli: --map option with per-map default databases"`

---

### Task 5: Models take the map

**Files:**
- Modify: `collatzlab/experiments.py`
- Create: `tests/data/golden_models_3n+1.json`
- Test: `tests/test_experiments_maps.py`

**Interfaces:**
- Consumes: Task 1 `AffineMap`, `STANDARD`; Task 2 engine with `amap`.
- Produces: `amap: AffineMap = STANDARD` keyword on `walk_validation`, `class_walk_validation`, `residue_spectrum`, `_residue_dp`, `_residue_tail`, `_class_prefix`, `_residue_chain`; every `3 * v + 1` / `(3 * v + 1) & mask` in those functions becomes `amap.a * v + amap.b` (masked where it was masked). Section functions default `amap` to `engine.amap` when not given. `cycle_nearmiss` is unchanged.

- [ ] **Step 1: Record the golden output before touching the code.** With the current code, write `tests/data/golden_models_3n+1.json` containing the `data` dicts of `walk_validation`, `class_walk_validation` and `residue_spectrum` for `CollatzEngine()` and `starts = list(range(2, 20001))` (convert tuple keys to strings; floats as repr).

- [ ] **Step 2: Write the failing tests** in `tests/test_experiments_maps.py`:
  - `test_standard_matches_golden`: the three sections with default arguments and with `amap=STANDARD` both reproduce the golden JSON exactly.
  - `test_residue_chain_minus`: `_residue_chain(3, amap=MINUS)[1] == [((3 * 1 - 1) & 7, 1.0)]`, i.e. `[(2, 1.0)]`.
  - `test_class_prefix_minus`: `_class_prefix(7, 4, amap=MINUS) == ["U", "D", "D"]` (7 -> 20 -> 10 -> 5).
  - `test_minus_sections_finish`: `class_walk_validation(CollatzEngine(amap=MINUS), list(range(2, 5001)))` returns within the test (no hang on starts 5 and 17) with `data["sample"] > 0`; `residue_spectrum` likewise.

- [ ] **Step 3: Run to verify they fail**
  Run: `python3 -m unittest tests.test_experiments_maps -v` - Expected: TypeError on `amap`.

- [ ] **Step 4: Implement** per the interfaces.

- [ ] **Step 5: Run new and existing experiment tests**
  Run: `python3 -m unittest tests.test_experiments_maps tests.test_experiments -v` - Expected: all OK.

- [ ] **Step 6: Commit**
  `git add collatzlab/experiments.py tests/data/golden_models_3n+1.json tests/test_experiments_maps.py && git commit -m "experiments: models parameterised by map (3n+1 output unchanged, golden-tested)"`

---

### Task 6: The comparison report sections

**Files:**
- Modify: `collatzlab/experiments.py`, `collatzlab/stats.py`
- Test: `tests/test_map_comparison.py`

**Interfaces:**
- Consumes: Task 3 `cycle_starts`, `db_map`; Task 5 `class_walk_validation(engine, starts, amap=...)` and its `data` keys `mae_m2`, `mae_m3`, `mae_m4`, `mae_m3_class`, `mae_m4_class`, `sample`.
- Produces:
  - `map_comparison(engine, starts, maps=(STANDARD, MINUS), mod=256) -> Dict` (section name `"map_comparison"`): runs `class_walk_validation` once per map on the same starts (a fresh engine per map; the passed engine is ignored). Markdown: one table with a row per map and columns sample, M2, M3, M4 aggregate MAE, M3 and M4 per-class MAE; then one sentence stating the M4 per-class ratio between the maps. `data = {"maps": {name: {...those six numbers}}}`. Registered in `SAMPLED_SECTIONS`.
  - `cycle_basins(conn) -> Dict` (section name `"cycle_basins"`): population counts from the database. Tables: (1) cycle, starts, share; (2) by decimal digit length of start: share per cycle; (3) by `start % 256`: the 8 classes with the highest and the 8 with the lowest share of non-trivial cycles. `data = {"total": int, "by_cycle": {min: count}, "by_band": {digits: {min: count}}, "by_class": {c: {min: count}}}` with all 256 classes. On a database without `cycle_starts`, returns markdown `"_Not a non-standard-map database._"` and empty data. Registered in `SECTIONS`.

- [ ] **Step 1: Write the failing tests** in `tests/test_map_comparison.py`:
  - `test_map_comparison_shape`: on `starts = list(range(2, 3001))`, `data["maps"]` has keys `"3n+1"` and `"3n-1"`, each with the six numbers, all finite and >= 0; markdown contains both names.
  - `test_cycle_basins_counts`: run `run_range` 1..3000 with MINUS into a temp db; `cycle_basins(conn)["data"]["total"] == 3000`; `by_cycle` sums to 3000 and equals the counts from computing each n with `CollatzEngine(amap=MINUS)`; `sum(by_class[c][k])` over all c, k equals 3000.
  - `test_cycle_basins_standard_db`: on a STANDARD db returns the not-applicable markdown.

- [ ] **Step 2: Run to verify they fail**
  Run: `python3 -m unittest tests.test_map_comparison -v` - Expected: ImportError for `map_comparison`.

- [ ] **Step 3: Implement** both sections and register them. `cycle_basins` uses SQL aggregates (`GROUP BY cycle, length(start)` and `start % 256` on `cycle_starts`; cycle-1 counts as totals from `sequences` minus those).

- [ ] **Step 4: Run the full suite** (it takes several minutes; run detached and poll the log):
  `setsid nohup python3 -m unittest discover -s tests > /tmp/full.log 2>&1 &` then check `tail /tmp/full.log` - Expected: `OK` (plus existing skips).

- [ ] **Step 5: Commit**
  `git add collatzlab/experiments.py collatzlab/stats.py tests/test_map_comparison.py && git commit -m "report: map_comparison and cycle_basins sections"`

---

### Task 7: The 3n-1 run and the report

**Files:**
- Create (data): `/mnt/data/collatzDatabase/collatz_3n-1.db`
- Create: `reports/map_comparison.md`, `reports/cycle_basins_3n-1.md`
- Modify: `README.md` (short `--map` section)

- [ ] **Step 1: Run 1..100,000,000 under 3n-1**, detached so it survives the session:
  `setsid nohup python3 -m collatzlab run --map 3n-1 --start 1 --end 100000000 --workers 4 > /mnt/data/collatzDatabase/run_3n-1.log 2>&1 &`
  Poll the log; on interruption use `python3 -m collatzlab resume --map 3n-1 --end 100000000`. Expected end state: `status --map 3n-1` reports 100,000,000 rows, 0 guard hits, cycles 1 / 5 / 17 only (any `new_cycles` entry is a finding to report, not an error).
- [ ] **Step 2: Write the reports**
  `python3 -m collatzlab stats --map 3n-1 --sections cycle_basins > reports/cycle_basins_3n-1.md`
  `python3 -m collatzlab stats --map 3n-1 --sections map_comparison --sample 2000000 > reports/map_comparison.md`
  Expected: both files non-empty; map_comparison shows both maps.
- [ ] **Step 3: Confirm the existing database was not touched**: `stat -c "%s %Y" collatz_lab.db` prints `199527657472 1793966524` (recorded 2026-12-21 before Task 1).
- [ ] **Step 4: README** - add a `--map` subsection (usage, database location, what `cycle` means).
- [ ] **Step 5: Commit**
  `git add reports/map_comparison.md reports/cycle_basins_3n-1.md README.md && git commit -m "3n-1 control: 1e8 run, cycle basins and model comparison reports"`
