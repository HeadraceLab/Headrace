#!/usr/bin/env bash
# Run the full test suite on several Python versions (requires uv). Optional: a tree-sitter environment and Linux containers (require podman or docker).
#
# Usage:
#   scripts/test-matrix.sh                 # Python 3.10–3.15
#   scripts/test-matrix.sh --tree-sitter   # plus a 3.12 environment with tree-sitter installed
#   scripts/test-matrix.sh --linux         # plus runs in python:3.10-slim and python:3.15-slim containers
#   scripts/test-matrix.sh --tree-sitter --linux   # both, and a python:3.12-slim container with tree-sitter installed
#   scripts/test-matrix.sh --jobs=N        # run up to N environments at the same time (default 1: one after another)
#   scripts/test-matrix.sh --coverage      # the py3.12 suite under coverage.py, recorded in docs/COVERAGE.md when it passes
#   scripts/test-matrix.sh --lint          # plus ruff (required: a finding fails py3.12) and mypy (its count reported) in py3.12
#
# The internal release gate also sets HEADRACE_PRIVATE_TERMS to the private term list (kept outside this repository).
# The parse isolation level is set with HEADRACE_TEST_PARSE_ISOLATION (off, suspicious, all; the default level when unset);
# every local version and the Linux containers run at that level, for example:
#   HEADRACE_TEST_PARSE_ISOLATION=off scripts/test-matrix.sh --linux
# Each environment prints its summary line, followed by the names of its failed tests and the path of its log; the
# whole pytest output of each environment is kept in $WORK/logs/<name>.log (WORK is defined below), overwritten by
# the next run. With --jobs=N above 1 the environments print in the same order and the same form, each as soon as
# it and those before it have finished; an environment that cannot be set up, or a container that cannot start,
# fails with a summary line that says so, and the others still run. Every suite runs with -rfEsx, so that its log
# names each failure, error, skip and expected failure with its reason.
# Each local environment's pytest runs with a temporary root of its own, $WORK/tmp/<name> (its --basetemp and TMPDIR
# in it), made before its suite and removed when it ends, so no two lanes share pytest's temporary directory. The
# lanes leave out the tests of measured time (HEADRACE_NO_TIMED=1, read by tests/conftest.py); after every lane has
# ended, the tests tests/_timed.py lists run alone in ts3.12 (py3.12 without --tree-sitter), the failing ones again
# up to two more times, and with --linux the whole list runs alone once more, the same way, in both containers,
# linux3.10 and linux3.15, the two at the same time. The line `timing` after the lanes says how they ended (counting
# items, as a lane's "deselected" does), and the line after it names any timed test that ran in none of the runs alone
# (skipped in each); a timed test that fails three times alone fails the run. Last come two tables read from the
# lanes' logs (scripts/matrix_skips.py, in the interpreter that lists the timed tests): the skips by reason with the
# lanes each occurs in, and the tests skipped in every lane, which ran in no lane; they change no exit status. Whatever ends the script
# before its summary, it says so on standard error with its status.
#
# An interrupt (Ctrl-C, SIGTERM, or SIGHUP from a closed terminal) is passed on to every running environment and run
# alone, again every two seconds, and the script exits with status 130 once they have ended. A run started with
# that signal already ignored (SIGHUP under nohup; SIGINT as a background job, &, of a non-interactive shell)
# cannot be ended by it, because a shell cannot reset a signal ignored at its start: SIGTERM ends such a run.
# What still runs
# HEADRACE_MATRIX_KILL_AFTER seconds after the interrupt (default 20, by the clock) is ended with SIGKILL, and so is
# everything still running when a second interrupt arrives; standard error names what was ended that way, as the
# summary names it. bash drops a SIGINT that lands just as a command of the script itself ends normally: if a Ctrl-C
# seems to do nothing, press it again. Two signals that arrive in the same instant may count as one on the bash that
# macOS ships (/bin/bash): the run then ends at the bound (20 s by default), or at once on the next Ctrl-C.
set -euo pipefail
exec 7>&2  # the run's own standard error, kept before any redirection: the EXIT trap's lines go there
unset HEADRACE_NO_TIMED HEADRACE_TIMED_RESULTS  # set by this script where it means them, never inherited

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WORK="${HEADRACE_MATRIX_DIR:-${TMPDIR:-/tmp}/headrace-matrix}"
VERSIONS=("3.10" "3.11" "3.12" "3.13" "3.14" "3.15")
DEPS=("pytest>=7" "pyyaml>=5.1" "setuptools>=77" "tomli>=1.1; python_version<'3.11'")
TS_DEPS=("tree-sitter>=0.25,<0.27" "tree-sitter-javascript>=0.25.0,<0.26" "tree-sitter-typescript>=0.23.2,<0.24"
         "tree-sitter-rust>=0.24.2,<0.25" "tree-sitter-go>=0.25.0,<0.26" "tree-sitter-java>=0.23.5,<0.24"
         "tree-sitter-kotlin>=1.1.0,<1.1.1" "tree-sitter-cpp>=0.23.4,<0.24" "tree-sitter-c-sharp>=0.24.0,<0.25"
         "tree-sitter-php>=0.25.3,<0.26" "tree-sitter-swift>=0.7.4,<0.7.5")
LINUX_TS="linuxts3.12"  # --tree-sitter --linux: the container with the TS_DEPS, the Python of ts3.12 (3.15 has no wheel of tree-sitter)
COVERAGE_LANE="py3.12"; COVERAGE_DEPS=("coverage>=7.4")
LINT_LANE="py3.12"  # --lint: ruff and mypy at these versions (docs/TESTING.md, "Lint and type check")
LINT_DEPS=("ruff==0.17.6" "mypy==2.4.1" "types-PyYAML==6.0.12.20261122")
WITH_TS=0; WITH_LINUX=0; WITH_COVERAGE=0; WITH_LINT=0; JOBS=1
KILL_AFTER="${HEADRACE_MATRIX_KILL_AFTER:-20}"  # seconds an interrupted job's process group is given before SIGKILL
if [[ ! $KILL_AFTER =~ ^[0-9]{1,6}$ ]]; then
  echo "HEADRACE_MATRIX_KILL_AFTER needs a whole number of seconds: $KILL_AFTER" >&2; exit 2
fi
KILL_AFTER=$((10#$KILL_AFTER))
for arg in "$@"; do
  case "$arg" in
    --tree-sitter) WITH_TS=1 ;;
    --linux) WITH_LINUX=1 ;;
    --coverage) WITH_COVERAGE=1 ;;
    --lint) WITH_LINT=1 ;;
    --jobs=*)
      JOBS="${arg#--jobs=}"
      if [[ ! $JOBS =~ ^[0-9]{1,6}$ ]] || (( 10#$JOBS < 1 )); then
        echo "--jobs needs a positive whole number: $arg" >&2; exit 2
      fi
      JOBS=$((10#$JOBS)) ;;
    *) echo "unknown argument: $arg" >&2; exit 2 ;;
  esac
done

# The end of the run, in either path: one EXIT trap. Whatever ends the script (its summary, an interrupt, a command
# that fails under errexit), every job still running (fg_job's and the parallel run's, each in a process group of its
# own) gets the interrupt and is waited for, and the temporary roots are removed; when the summary was not reached, a
# line on the run's own standard error (descriptor 7) says so with the status. An interrupt (SIGINT, TERM, or HUP from
# a closed terminal) ends the run with status 130: no later environment starts and the timed tests do not run alone
INTERRUPTS=(INT TERM HUP)  # the signals that end the run as an interrupt: every trap below names this one list
names=(); shown=(); pids=(); started=0; printed=0; running=0; FG_PID=""; WAITER_PID=""; SUMMARY=0
ENDING=0; ASKED=0; AGAIN=0  # the EXIT trap is under way; an interrupt has asked for the end; a second one came
end_jobs() {  # the interrupt passed on to every job that has not ended, and again every two seconds while a process
  # of its group runs (a SIGINT that lands on a process between its fork and its exec is lost: review R2-L3 of
  # f0ab1ba9), then the wait for every process of their groups, KILL_AFTER seconds at most or until a second interrupt
  # (AGAIN); what still runs then is ended with SIGKILL and named on the run's standard error (review M-2 of dd22a8a8)
  local i n alive=0 targets=() labels=() killed=() resender
  for (( i = printed; i < started; i++ )); do  # a job with a status has ended: its group id may be another's now
    if [[ ! -f "$WORK/jobs/${names[i]}" ]]; then targets+=("${pids[i]}"); labels+=("${shown[i]}"); fi
  done
  if [[ -n $WAITER_PID ]]; then kill "$WAITER_PID" 2>/dev/null || true; fi
  if (( ${#targets[@]} == 0 )); then wait || true; return 0; fi
  for i in "${targets[@]}"; do disown "$i" 2>/dev/null || true; done  # out of bash's job table: whatever ends them
  # now (SIGKILL below, a TERM from the terminal), no bash reports it on the run's standard error ("Killed", printed
  # when the job is reaped or at a later command, depending on bash's version: seen in linux3.15). The groups are
  # watched with kill -0 instead, and bash still reaps the processes
  for i in "${targets[@]}"; do kill -INT -- "-$i" 2>/dev/null || true; done
  mkdir -p "$WORK/tmp"; : >"$WORK/tmp/passing-on"
  { n=0; while [[ -e $WORK/tmp/passing-on ]] && kill -0 $$ 2>/dev/null; do  # ends within 0.2 seconds once the
      # file is gone or the script has ended
      sleep 0.2; n=$((n + 1))
      if (( n % 10 == 0 )); then for i in "${targets[@]}"; do kill -INT -- "-$i" 2>/dev/null || true; done; fi
    done; } 7>&- &
  resender=$!
  n=$SECONDS
  while :; do  # bash reaps an ended job at once, so a group that answers holds a live process: the job itself or what
    # it left. The groups are looked at before AGAIN, so a second interrupt recorded before the first look (sent
    # together with the first) still ends them (review M-3 of f81ea721); the bound is the shell's clock, not turns
    alive=0
    for i in "${targets[@]}"; do if kill -0 -- "-$i" 2>/dev/null; then alive=1; fi; done
    if (( alive == 0 || AGAIN == 1 || SECONDS - n > KILL_AFTER )); then break; fi
    sleep 0.2 || AGAIN=1  # a sleep ended by a signal had it from the terminal: a second interrupt, trap or no trap
  done
  if (( alive == 1 )); then
    for (( i = 0; i < ${#targets[@]}; i++ )); do
      if kill -KILL -- "-${targets[i]}" 2>/dev/null; then killed+=("${labels[i]}"); fi
    done
    for (( n = 0; n < 25 && alive == 1; n++ )); do  # SIGKILL takes at once; bash reaps the processes it started
      alive=0
      for i in "${targets[@]}"; do if kill -0 -- "-$i" 2>/dev/null; then alive=1; fi; done
      if (( alive == 1 )); then sleep 0.2 || :; fi
    done
  fi
  if (( ${#killed[@]} > 0 && AGAIN == 1 )); then
    echo "test-matrix.sh: SIGKILL to what still ran at a second interrupt: ${killed[*]}" >&7
  elif (( ${#killed[@]} > 0 )); then
    echo "test-matrix.sh: SIGKILL to what still ran $KILL_AFTER s after the interrupt: ${killed[*]}" >&7
  fi
  rm -f "$WORK/tmp/passing-on"
  wait || true
}
on_exit() {
  local code=$?
  ENDING=1  # from here an interrupt only ends the wait for the jobs (on_signal): the trap's work is done once
  exec 2>/dev/null  # bash's own notices of what a signal ended ("Killed", "Hangup", printed when it reaps a process
  # of the script, at a time that depends on its version) go nowhere; the EXIT trap writes its lines to descriptor 7
  set +e
  end_jobs
  for i in 1 2 3; do rm -rf "$WORK/tmp" 2>/dev/null && break; done  # again if an interrupt ended the rm
  if (( SUMMARY == 0 )); then echo "test-matrix.sh ended before its summary (status $code)" >&7; fi
  exit "$code"
}
interrupt() {
  ENDING=1; exit 130
}
on_signal() {  # the one trap of the interrupts, set once. It only records: the run ends where it next waits or starts
  # a job (await, start_job: an interrupt from the terminal ends the wait builtin at once), outside the trap, since
  # bash runs no trap for a signal whose trap is running (an EXIT trap run from the INT trap never saw a second INT).
  # After the first, an interrupt is a second one: it ends the EXIT trap's wait for the jobs at once. (The bash
  # that macOS ships, /bin/bash, runs no trap for an INT that lands in the wait builtin in the same instant as a TERM
  # or HUP: the two count as one)
  if (( ASKED == 1 || ENDING == 1 )); then AGAIN=1; else ASKED=1; fi
}
asked() {  # the end of the run when an interrupt has asked for it
  if (( ASKED == 1 )); then interrupt; fi
}
trap on_exit EXIT
trap on_signal "${INTERRUPTS[@]}"
run_lanes=()  # the lanes of this run, in the order their blocks are printed
for v in "${VERSIONS[@]}"; do run_lanes+=("py$v"); done
if [[ $WITH_TS == 1 ]]; then run_lanes+=("ts3.12"); fi
if [[ $WITH_LINUX == 1 ]]; then run_lanes+=("linux3.10" "linux3.15"); fi
if [[ $WITH_LINUX == 1 && $WITH_TS == 1 ]]; then run_lanes+=("$LINUX_TS"); fi

mkdir -p "$WORK/logs"
status=0
report() {  # name log: the summary line (the last line of the output), then the FAILED and ERROR lines of pytest's short summary
  local name="$1" log="$2" count
  printf '%-10s %s\n' "$name" "$(tail -n 1 "$log")"
  count="$(grep -cE '^(FAILED|ERROR) ' "$log" || true)"
  if (( count > 0 )); then
    grep -E '^(FAILED|ERROR) ' "$log" | sed -n '1,20s/^/  /p'
    if (( count > 20 )); then printf '  ... and %d more\n' $((count - 20)); fi
    printf '  full output: %s\n' "$log"
  fi
}
STARTED_PID=""
start_group() {  # command...: the command in the background as a job of its own process group (set -m while it
  # starts), so that it receives SIGINT as a serial run's suite does (bash ignores SIGINT in a background job without
  # job control); its pid in STARTED_PID. bash's note when the child's setpgid races the parent's ("child setpgid
  # (<pid> to <pid>): Operation not permitted", seen under load; the parent's call sets the group) is printed before
  # the command's own redirections, so it goes to /dev/null here, and the command's standard error is the caller's
  set -m
  { ( exec 2>&3 3>&- 7>&-; set +m +e; trap - "${INTERRUPTS[@]}" EXIT; "$@" ) </dev/null & } 3>&2 2>/dev/null
  STARTED_PID=$!
  set +m
}
start_job() {  # name label command...: the command as a job of its own process group (start_group), known to the EXIT
  # trap before an interrupt is handled: an interrupt is only recorded (on_signal), and handled before the job starts
  # or once its pid is recorded (as names[started], its label for a person, the name the summary prints, as
  # shown[started], and pids[started]). (An interrupt handled while the job started
  # either waited for the job to end or left it running: review R2-L3 of f0ab1ba9. The trap itself is set once, not
  # around each job: the bash that macOS ships (/bin/bash) died of SIGSEGV once in 300 races when its trap was changed
  # as the signal came.)
  local name="$1" label="$2"; shift 2
  asked
  start_group "$@"
  names[started]=$name; shown[started]=$label; pids[started]=$STARTED_PID; started=$((started + 1))
  asked
}
await() {  # all|any pid...: wait until every pid has ended (all) or one of them (any), for about two seconds at most,
  # through a waiter in the background (its command holds the word waiter) that the wait builtin waits for. A signal
  # the script traps ends the wait builtin at once and runs its trap, whether it was sent to the process group or to
  # the script's pid alone, where bash holds it while a foreground command runs (and drops a SIGINT that the command
  # did not die of); one that lands just before the wait builtin is held until the waiter ends by itself. A waiter
  # ended by a signal from outside means an interrupt.
  local code=0
  asked
  sh -c 'mode=$1; shift; n=0
    while [ "$n" -lt 10 ]; do
      alive=0
      for p; do if kill -0 "$p" 2>/dev/null; then alive=1; elif [ "$mode" = any ]; then exit 0; fi; done
      if [ "$alive" = 0 ]; then exit 0; fi
      sleep 0.2; n=$((n + 1))
    done' waiter "$@" 7>&- &
  WAITER_PID=$!
  wait "$WAITER_PID" 2>/dev/null || code=$?  # bash's notice of a waiter a signal ended (HUP, TERM) goes nowhere
  WAITER_PID=""
  if (( code > 128 )); then interrupt; fi
  asked
}
fg_job() {  # label command...: the command as a job of its own process group, which an interrupt ends (the EXIT trap passes
  # the signal on to the job's group). The script waits for it through await, never through a foreground command or
  # a wait builtin on the job itself: bash alone does not run its SIGINT trap every time (not when a foreground
  # command catches SIGINT and exits normally, nor always when one is killed by it, nor when the signal lands just
  # before a wait builtin: the interrupt tests failed 1 time in 6 to 120 on each of these)
  local code=0 label="$1"; shift
  start_job fg "$label" "$@"
  FG_PID=$STARTED_PID
  while kill -0 "$FG_PID" 2>/dev/null; do await all "$FG_PID"; done
  wait "$FG_PID" || code=$?
  FG_PID=""; printed=$started  # it has ended
  return "$code"
}
covered() {  # name: whether the environment is the coverage lane of this run (--coverage)
  [[ $WITH_COVERAGE == 1 && $1 == "$COVERAGE_LANE" ]]
}
lane_root() {  # name: a fresh temporary root of the lane's own, $WORK/tmp/<name>, with the TMPDIR of its suite in it
  rm -rf "$WORK/tmp/$1"; mkdir -p "$WORK/tmp/$1/tmp"
}
lane() {  # name: the lane's suite in its own temporary root, made before and removed after, in either path (inside
  # the lane's job, so that no command of the script itself runs as the job starts)
  local code=0
  lane_root "$1"; suite "$1" || code=$?; rm -rf "$WORK/tmp/$1"
  return "$code"
}
suite() {  # name: the environment's suite in the repository, without the tests of measured time, in its temporary
  # root (lane_root before, removed after); the coverage lane's under coverage.py
  local root="$WORK/tmp/$1"
  if covered "$1"; then
    (cd "$ROOT" && HEADRACE_NO_TIMED=1 TMPDIR="$root/tmp" COVERAGE_FILE="$WORK/logs/$1.coverage" "$WORK/$1/bin/python" \
      -m coverage run --branch --source=src/headrace -m pytest -q -p no:cacheprovider -rfEsx --basetemp="$root/pytest")
  else
    (cd "$ROOT" && HEADRACE_NO_TIMED=1 TMPDIR="$root/tmp" "$WORK/$1/bin/python" -m pytest -q -p no:cacheprovider -rfEsx \
      --basetemp="$root/pytest")
  fi
}
coverage_setup() {  # name log: coverage.py installed into the coverage lane and importable there; status 4 when not
  if { uv pip install -q -p "$WORK/$1/bin/python" "${COVERAGE_DEPS[@]}" &&
       "$WORK/$1/bin/python" -c "import coverage"; } >"$2" 2>&1; then return 0; fi
  echo "coverage.py could not be installed or imported in $1, so its suite did not run: see $2" >>"$2"; return 4
}
coverage_record() {  # name status: after the coverage lane's suite passed, its figures as a record in docs/COVERAGE.md
  covered "$1" || return 0
  case "$2" in
    0) ;;
    4) printf '  coverage not recorded: coverage.py could not be installed or imported\n'; return 0 ;;
    *) printf '  coverage not recorded: the suite did not pass\n'; return 0 ;;
  esac
  local log="$WORK/logs/$1.coverage.log"
  if fg_job "$1" coverage_figures "$1" >"$log" 2>&1; then
    printf '  coverage: %s\n' "$(tail -n 1 "$log")"
  else
    printf '  coverage not recorded: see %s\n' "$log"; status=1
  fi
}
coverage_figures() {  # name: the coverage lane's figures as json, then their record in docs/COVERAGE.md
  local data="$WORK/logs/$1.coverage"
  (cd "$ROOT" && COVERAGE_FILE="$data" "$WORK/$1/bin/python" -m coverage json -q -o "$data.json" &&
    COVERAGE_FILE="$data" "$WORK/$1/bin/python" scripts/coverage_record.py "$data.json" --output docs/COVERAGE.md)
}
linted() {  # name: whether the environment is the lint lane of this run (--lint)
  [[ $WITH_LINT == 1 && $1 == "$LINT_LANE" ]]
}
lint() {  # name: ruff and mypy in the lint lane, after its suite; their lines go to logs/<name>.lint and the status
  # (1 when ruff found anything or the tools could not be installed; mypy's count never fails) to logs/<name>.lint.status
  local py="$WORK/$1/bin/python" out="$WORK/logs/$1.lint" ruff="$WORK/logs/$1.ruff.log" mypy="$WORK/logs/$1.mypy.log"
  local code=0 found
  if ! uv pip install -q -p "$py" "${LINT_DEPS[@]}" >"$ruff" 2>&1; then
    printf '  ruff not run: the linters could not be installed: see %s\n' "$ruff" >"$out"; echo 1 >"$out.status"
    return 0
  fi
  if (cd "$ROOT" && "$py" -m ruff check --no-cache src tests scripts) >"$ruff" 2>&1; then
    printf '  ruff: no findings\n' >"$out"
  else
    found="$(grep -E '^Found [0-9]+ errors?' "$ruff" | tail -n 1 || true)"
    printf '  ruff failed (%s): see %s\n' "${found:-it did not run}" "$ruff" >"$out"; code=1
  fi
  (cd "$ROOT" && "$py" -m mypy --cache-dir "$WORK/mypy-cache" src/headrace) >"$mypy" 2>&1 || true
  printf '  mypy (reported, not required): %s\n' "$(tail -n 1 "$mypy")" >>"$out"
  echo "$code" >"$out.status"
}
lint_report() {  # name: the lines of the lint lane under its block; a ruff finding fails the run
  linted "$1" || return 0
  local out="$WORK/logs/$1.lint"
  if [[ ! -f $out.status ]]; then printf '  ruff not run: the environment was not set up\n'; status=1; return 0; fi
  cat "$out"
  if [[ "$(cat "$out.status")" != 0 ]]; then status=1; fi
}
run_env() {  # name python-version extra-deps...
  local name="$1" version="$2" code=0; shift 2
  rm -f "$WORK/logs/$name.lint" "$WORK/logs/$name.lint.status"
  fg_job "$name" uv venv -q --allow-existing "$WORK/$name" -p "$version"  # every long command of the script itself
  fg_job "$name" uv pip install -q -p "$WORK/$name/bin/python" "${DEPS[@]}" "$@"  # is a job (fg_job), which an interrupt ends
  local log="$WORK/logs/$name.log"
  if covered "$name"; then fg_job "$name" coverage_setup "$name" "$log" || code=$?; fi
  if (( code == 0 )); then fg_job "$name" lane "$name" >"$log" 2>&1 || code=1; fi
  if linted "$name"; then fg_job "$name" lint "$name"; fi
  if (( code != 0 )); then status=1; fi
  report "$name" "$log"
  lint_report "$name"
  if covered "$name"; then COVERAGE_CODE=$code; fi
}

# ------------------------------------------------------------------------- the tests of measured time, alone
TIMED_ENV="py3.12"; if [[ $WITH_TS == 1 ]]; then TIMED_ENV="ts3.12"; fi
LINUX_ALONE=("3.10" "3.15")  # with --linux the whole list runs alone once more in both containers, at the same time
alone_host() {  # log nodes...: the nodes alone in $TIMED_ENV, in a temporary root of their own, $WORK/tmp/timing
  local log="$1" root="$WORK/tmp/timing" code=0; shift
  rm -rf "$root"; mkdir -p "$root/tmp"
  (cd "$ROOT" && TMPDIR="$root/tmp" HEADRACE_TIMED_RESULTS=1 "$WORK/$TIMED_ENV/bin/python" -m pytest -q \
    -p no:cacheprovider -rfEsx --basetemp="$root/pytest" "$@") >"$log" 2>&1 || code=$?
  rm -rf "$root"
  return $code
}
alone_linux() {  # version log nodes...: the nodes alone in one python:<version>-slim container
  local v="$1" log="$2"; shift 2
  run_container "$v" "$log" -e HEADRACE_TIMED_RESULTS=1 -e "MATRIX_NODES=$*"
}
results() {  # log outcomes: the node ids of the log's timed-result lines (tests/conftest.py) whose outcome matches
  awk -F'\t' -v want="$2" '$1 == "timed-result" && $2 ~ want { print $3 }' "$1"
}
alone_try() {  # part k: try k of a part of the runs alone (timing: on the host; timing-linux<version>: in that
  # container) as a job's command: the nodes of $WORK/jobs/<part>.next alone into logs/<part>.<k>.log, its exit
  # status into $WORK/jobs/<part>.<k> (written whole, by a rename)
  local part="$1" k="$2" nodes=() node code=0
  while IFS= read -r node; do nodes+=("$node"); done <"$WORK/jobs/$part.next"
  case "$part" in
    timing) alone_host "$WORK/logs/$part.$k.log" "${nodes[@]}" || code=$? ;;
    *) alone_linux "${part#timing-linux}" "$WORK/logs/$part.$k.log" "${nodes[@]}" || code=$? ;;
  esac
  echo "$code" >"$WORK/jobs/$part.$k.tmp"; mv "$WORK/jobs/$part.$k.tmp" "$WORK/jobs/$part.$k"
}
running() {  # pid...: whether one of them still runs
  local pid
  for pid; do if kill -0 "$pid" 2>/dev/null; then return 0; fi; done
  return 1
}
run_alone() {  # part...: the timed tests (TIMED_NODES) alone in each part, the parts at the same time, each try a job
  # of its own (an interrupt ends it); a part whose try failed runs again the failing tests of that try (their
  # functions, every parameter), or the same nodes when it names none, up to three tries. Each part's verdict goes
  # to $WORK/jobs/<part>.try: "1 <k> of 3 runs", or "0 3 of 3 runs failed: <the first failing test>"
  local part k code first node label pending=("$@") next=() started_here=() failed=()
  for part in "$@"; do printf '%s\n' "${TIMED_NODES[@]}" >"$WORK/jobs/$part.next"; done
  for k in 1 2 3; do
    started_here=()
    for part in "${pending[@]}"; do
      label="timing ($TIMED_ENV)"; if [[ $part != timing ]]; then label="timing (${part#timing-})"; fi
      start_job "$part.$k" "$label" alone_try "$part" "$k"; started_here+=("$STARTED_PID")
    done
    while running "${started_here[@]}"; do await all "${started_here[@]}"; done
    wait "${started_here[@]}" 2>/dev/null || true
    printed=$started  # every job started so far has ended
    next=()
    for part in "${pending[@]}"; do
      code="$(cat "$WORK/jobs/$part.$k" 2>/dev/null || echo 1)"  # a try killed from outside wrote no status
      if [[ $code == 0 ]]; then echo "1 $k of 3 runs" >"$WORK/jobs/$part.try"; continue; fi
      failed=()
      while IFS= read -r node; do failed+=("$node"); done < <(
        results "$WORK/logs/$part.$k.log" '^(failed|error)$' | sed 's/\[.*//' | sort -u)
      if (( ${#failed[@]} > 0 )); then printf '%s\n' "${failed[@]}" >"$WORK/jobs/$part.next"; fi
      if (( k < 3 )); then next+=("$part"); continue; fi
      first="$(results "$WORK/logs/$part.3.log" '^(failed|error)$' | sed -n 1p)"
      if [[ -z $first ]]; then
        first="$(sed -n -E 's/^(FAILED|ERROR) ([^ ]+).*/\2/p' "$WORK/logs/$part.3.log" | sed -n 1p)"
      fi
      if [[ -z $first ]]; then first="exit status $code"; fi
      echo "0 3 of 3 runs failed: $first" >"$WORK/jobs/$part.try"
    done
    if (( ${#next[@]} == 0 )); then break; fi
    pending=("${next[@]}")
  done
}
items() {  # logs...: how many items (each parameter of a test once) their timed-result lines name: the unit of a
  # lane's "deselected", so the timing line's number for the run alone is the number each lane deselects
  awk -F'\t' '$1 == "timed-result" { print $3 }' "$@" | sort -u | wc -l | tr -d ' '
}
plural() {  # count one many: the word that agrees with the count
  if (( $1 == 1 )); then echo "$2"; else echo "$3"; fi
}
TIMED_NODES=(); COVERAGE_CODE=1
coverage_after_timing() {  # with --coverage: the timed tests (left out of the lanes) once more alone in the coverage
  # lane under coverage.py, appended to its data, then the record (its line after the timing line)
  [[ $WITH_COVERAGE == 1 ]] || return 0
  local name="$COVERAGE_LANE" root="$WORK/tmp/timing-coverage"
  if [[ $COVERAGE_CODE == 0 ]] && (( ${#TIMED_NODES[@]} > 0 )); then
    rm -rf "$root"; mkdir -p "$root/tmp"
    fg_job "timing ($name, coverage)" coverage_timed "$name" "$root" >"$WORK/logs/$name.timed-coverage.log" 2>&1 || true  # the verdict is the timing line's
    rm -rf "$root"
  fi
  coverage_record "$name" "$COVERAGE_CODE"
}
coverage_timed() {  # name root: the timed tests alone under coverage.py, appended to the coverage lane's data
  (cd "$ROOT" && TMPDIR="$2/tmp" COVERAGE_FILE="$WORK/logs/$1.coverage" "$WORK/$1/bin/python" -m coverage run \
      --append --branch --source=src/headrace -m pytest -q -p no:cacheprovider -rfEsx --basetemp="$2/pytest" \
      "${TIMED_NODES[@]}")
}
timing_line() {  # verdict text: the timing line, after the lanes
  printf '%-10s %s %s\n' timing "$1" "$2"
}
PART_TEXT=""; FAILED_LOGS=()
part_text() {  # part words: "<items> <words> (<its verdict>)" of a part of the runs alone into PART_TEXT; its third
  # log into FAILED_LOGS and status=1 when it failed three times
  local part="$1" words="$2" ok try
  local logs=() log count=0
  read -r ok try <"$WORK/jobs/$part.try"
  for log in "$WORK/logs/$part".[123].log; do if [[ -f $log ]]; then logs+=("$log"); fi; done
  if (( ${#logs[@]} > 0 )); then count="$(items "${logs[@]}")"; fi
  PART_TEXT="$count ${words/<tests>/$(plural "$count" test tests)} ($try)"
  if [[ $ok != 1 ]]; then FAILED_LOGS+=("$WORK/logs/$part.3.log"); status=1; fi
}
timing_phase() {  # after every lane: the timed tests alone, on the host and, with --linux, in both containers; the
  # timing line, the full outputs of the failed parts, and the line after it naming the timed tests that ran in none
  # of the runs alone (skipped in each)
  local logs="$WORK/logs" nodes=() node text v skipped never failures=0
  rm -f "$logs"/timing.* "$logs"/timing-linux*
  mkdir -p "$WORK/jobs"; rm -f "$WORK/jobs"/timing*
  if [[ ! -x $WORK/$TIMED_ENV/bin/python ]] || grep -q 'the environment could not be set up' "$logs/$TIMED_ENV.log" 2>/dev/null; then
    timing_line FAIL "the environment $TIMED_ENV was not set up, so the timed tests did not run"; status=1; return 0
  fi
  if ! fg_job timing "$WORK/$TIMED_ENV/bin/python" -I "$ROOT/tests/_timed.py" "$ROOT" >"$logs/timing.nodes" 2>"$logs/timing.list.log"; then
    timing_line FAIL "the list of the timed tests could not be made (tests/_timed.py): see $logs/timing.list.log"
    status=1; return 0
  fi
  while IFS= read -r node; do if [[ -n $node ]]; then nodes+=("$node"); fi; done <"$logs/timing.nodes"
  if (( ${#nodes[@]} == 0 )); then timing_line PASS "0 tests alone in $TIMED_ENV, none to run"; return 0; fi
  TIMED_NODES=("${nodes[@]}"); FAILED_LOGS=()
  run_alone timing  # alone: no lane and no container runs beside it
  part_text timing "<tests> alone in $TIMED_ENV"; text="$PART_TEXT"
  skipped="$(results "$logs/timing.1.log" '^skipped$')"
  if [[ $WITH_LINUX == 1 && -z $engine ]]; then
    text="$text, not run in linux${LINUX_ALONE[0]} and linux${LINUX_ALONE[1]}: no container engine found (podman or docker)"
    status=1; failures=1
  elif [[ $WITH_LINUX == 1 ]]; then
    run_alone "${LINUX_ALONE[@]/#/timing-linux}"
    for v in "${LINUX_ALONE[@]}"; do part_text "timing-linux$v" "alone in linux$v"; text="$text, $PART_TEXT"; done
    skipped="$(printf '%s\n' "$skipped" | grep -vxF -f <(cat "$logs"/timing-linux*.[123].log | \
      awk -F'\t' '$1 == "timed-result" && $2 != "skipped" { print $3 }') || true)"
  fi
  if (( ${#FAILED_LOGS[@]} > 0 || failures > 0 )); then timing_line FAIL "$text"; else timing_line PASS "$text"; fi
  for node in ${FAILED_LOGS[@]+"${FAILED_LOGS[@]}"}; do printf '  full output: %s\n' "$node"; done
  never="$(printf '%s\n' "$skipped" | awk 'NF { printf "%s%s", (n++ ? ", " : ""), $0 }')"
  if [[ -n $never ]]; then printf '  skipped in every alone run: %s\n' "$never"; fi
  return 0
}

skip_tables() {  # the two tables at the end, read from the lanes' logs: the skips by reason with the lanes each occurs
  # in, and the tests skipped in every lane (run in no lane); a run of scripts/matrix_skips.py, which changes no exit
  # status, as a job (an interrupt ends it), in the interpreter that lists the timed tests
  local name logs=()
  for name in "${run_lanes[@]}"; do logs+=("$name=$WORK/logs/$name.log"); done
  if [[ ! -x $WORK/$TIMED_ENV/bin/python ]]; then
    printf 'skips by reason: not read (the environment %s was not set up)\n' "$TIMED_ENV"; return 0
  fi
  fg_job skips "$WORK/$TIMED_ENV/bin/python" -I "$ROOT/scripts/matrix_skips.py" "${logs[@]}" ||
    printf 'skips by reason: not read (scripts/matrix_skips.py failed)\n'
}

engine=""; terms_mount=()
if [[ $WITH_LINUX == 1 ]]; then  # the container part: defined only when the containers run
  linux_setup() {  # the container engine and the mounts and variables every container gets
    engine="$(command -v podman || command -v docker || true)"
    if [[ -n "${HEADRACE_PRIVATE_TERMS:-}" ]]; then
      terms_mount=(-v "$HEADRACE_PRIVATE_TERMS:/terms.txt:ro" -e HEADRACE_PRIVATE_TERMS=/terms.txt)
    fi
    # Pass the parse isolation level into the containers too (the su below has no -, so the variable reaches the ordinary user's test process)
    if [[ -n "${HEADRACE_TEST_PARSE_ISOLATION:-}" ]]; then
      terms_mount+=(-e "HEADRACE_TEST_PARSE_ISOLATION=$HEADRACE_TEST_PARSE_ISOLATION")
    fi
    # In a git worktree, .git is a file pointing to the main repository: mount the main repository's git directory
    # read-only at its original path, otherwise the container has no git repository and the repository hygiene
    # checks (with the private term list set) fail
    if [[ -f "$ROOT/.git" ]]; then
      common="$(git -C "$ROOT" rev-parse --path-format=absolute --git-common-dir)"
      terms_mount+=(-v "$common:$common:ro")
    fi
  }
  # Temporary roots: the containers are isolated already: each runs in a container of its own (--rm), whose /tmp, and pytest's
  # temporary directory in it, no other lane sees; so they get no temporary root under $WORK
  run_container() {  # python-version log [engine options]: the suite in a python:<version>-slim container, its output
    # into the log; the lanes pass -e HEADRACE_NO_TIMED=1 (the tree-sitter container also -e MATRIX_EXTRA=<TS_DEPS>), the
    # run alone -e HEADRACE_TIMED_RESULTS=1 -e MATRIX_NODES=<ids>
    local v="$1" log="$2"; shift 2
    "$engine" run --rm -v "$ROOT:/src:ro" ${terms_mount[@]+"${terms_mount[@]}"} "$@" "docker.io/library/python:$v-slim" bash -c '
      set -eo pipefail  # a test failure makes the container exit non-zero, so the outer loop records the failure
      # do not continue if update fails: without git the repository hygiene checks are skipped and the release gate silently stops working
      apt-get update -qq >/dev/null
      apt-get install -y -qq git >/dev/null 2>&1
      command -v git >/dev/null || { echo "git is missing in the container; cannot run the repository hygiene checks" >&2; exit 1; }
      mkdir /work && cd /src && tar --exclude=.venv --exclude="*.egg-info" --exclude=__pycache__ -cf - . | tar -xf - -C /work
      # pytest at one version, so that the version the lane ran is the one written here; MATRIX_EXTRA: the TS_DEPS of
      # the tree-sitter container, empty in the others
      pip install -q --root-user-action=ignore "pytest==9.2.0" "pyyaml>=5.1" "setuptools>=77" "tomli>=1.1; python_version<\"3.11\"" $MATRIX_EXTRA >/dev/null
      # run as an ordinary user: root ignores permission bits, so cases relying on read-only or unreadable permissions could only be skipped as root
      useradd -m tester && chown -R tester /work
      # keep a pipeline as the last command: bash execs a last simple command, which would make su process 1 of the
      # container, and su does not reap the orphans the suite leaves, where bash does
      su tester -c "git config --global --add safe.directory \"*\" && cd /work && python -m pytest -q -p no:cacheprovider -rfEsx $MATRIX_NODES" 2>&1 | cat' >"$log" 2>&1
  }
fi


# --jobs=N above 1: each environment runs as a background job that writes its exit status to $WORK/jobs/<name>
# when it ends; the loop below starts a job whenever fewer than N run and prints the blocks in the usual order
job() {  # name: set up and run one environment into its log; the exit status is the environment's
  local name="$1" log="$WORK/logs/$1.log" code
  case "$name" in
    linux*)
      if [[ -z "$engine" ]]; then echo "no container engine found (podman or docker): see $log" >"$log"; return 1; fi
      local with=()  # the tree-sitter container: the TS_DEPS installed in it as well
      if [[ $name == "$LINUX_TS" ]]; then with=(-e "MATRIX_EXTRA=${TS_DEPS[*]}"); fi
      code=0; run_container "${name##*[a-z]}" "$log" -e HEADRACE_NO_TIMED=1 ${with[@]+"${with[@]}"} || code=$?
      # the engine's own errors (the container could not be created or its command not run) are 125 to 127
      if (( code >= 125 && code <= 127 )); then echo "the container could not start (exit status $code): see $log" >>"$log"; fi
      return $code ;;
  esac
  local version="${name#py}" extra=() code
  rm -f "$WORK/logs/$name.lint" "$WORK/logs/$name.lint.status"
  if [[ $name == ts3.12 ]]; then version=3.12; extra=("${TS_DEPS[@]}"); fi
  if ! { uv venv -q --allow-existing "$WORK/$name" -p "$version" &&
         uv pip install -q -p "$WORK/$name/bin/python" "${DEPS[@]}" ${extra[@]+"${extra[@]}"}; } >"$log" 2>&1; then
    echo "the environment could not be set up: see $log" >>"$log"; return 1
  fi
  code=0
  if covered "$name"; then coverage_setup "$name" "$log" || code=$?; fi
  if (( code == 0 )); then lane "$name" >"$log" 2>&1 || code=$?; fi
  if linted "$name"; then lint "$name"; fi
  return "$code"
}

job_with_status() {  # name: job, then its exit status into $WORK/jobs/<name> (written whole, by a rename)
  job "$1"; echo $? >"$WORK/jobs/$1.tmp"
  mv "$WORK/jobs/$1.tmp" "$WORK/jobs/$1"
}

if (( JOBS == 1 )); then
  for v in "${VERSIONS[@]}"; do run_env "py$v" "$v"; done
  if [[ $WITH_TS == 1 ]]; then run_env "ts3.12" "3.12" "${TS_DEPS[@]}"; fi

  if [[ $WITH_LINUX == 1 ]]; then
    linux_setup
    for name in "${run_lanes[@]}"; do
      if [[ $name != linux* ]]; then continue; fi
      fg_job "$name" job "$name" || status=1  # as with --jobs: without an engine, or a container that cannot start, it says so
      report "$name" "$WORK/logs/$name.log"
    done
  fi
  timing_phase
  coverage_after_timing
  skip_tables
  asked
  SUMMARY=1
  exit $status  # the EXIT trap removes every temporary root
fi

names+=("${run_lanes[@]}")
if [[ $WITH_LINUX == 1 ]]; then linux_setup 2>/dev/null || engine=""; fi
rm -rf "$WORK/jobs"; mkdir -p "$WORK/jobs"
# Each job gets a process group of its own (start_group), and the EXIT trap (above) passes SIGINT on to it
while :; do
  running=0
  for (( i = printed; i < started; i++ )); do
    if [[ ! -f "$WORK/jobs/${names[i]}" ]]; then running=$((running + 1)); fi
  done
  while (( running < JOBS && started < ${#names[@]} )); do
    start_job "${names[started]}" "${names[started]}" job_with_status "${names[started]}"
    running=$((running + 1))
  done
  while (( printed < started )); do
    # a job whose process is gone without a status (killed from outside) failed; the status is looked for again
    # after the process, as a job that ended between the two looks has written it
    if [[ ! -f "$WORK/jobs/${names[printed]}" ]]; then
      if kill -0 "${pids[printed]}" 2>/dev/null; then break; fi
      if [[ ! -f "$WORK/jobs/${names[printed]}" ]]; then
        echo "${names[printed]} ended without an exit status: see $WORK/logs/${names[printed]}.log" \
          >>"$WORK/logs/${names[printed]}.log"
        echo 1 >"$WORK/jobs/${names[printed]}"
      fi
    fi
    code="$(cat "$WORK/jobs/${names[printed]}")"  # read once: the verdict and the coverage record use the same
    if [[ $code != 0 ]]; then status=1; fi
    report "${names[printed]}" "$WORK/logs/${names[printed]}.log"
    lint_report "${names[printed]}"
    if covered "${names[printed]}"; then COVERAGE_CODE=$code; fi
    printed=$((printed + 1))
  done
  if (( printed == ${#names[@]} )); then break; fi
  alive=()
  for (( i = printed; i < started; i++ )); do
    if [[ ! -f "$WORK/jobs/${names[i]}" ]]; then alive+=("${pids[i]}"); fi
  done
  if (( ${#alive[@]} > 0 )); then await any "${alive[@]}"; fi
done
wait
timing_phase
coverage_after_timing
skip_tables
asked
SUMMARY=1
exit $status  # the EXIT trap removes every temporary root
