"""The ticket runner: order, retry, resume, stop, merge, audit. Fake worker only."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
START = ROOT / "bin" / "run-all-tickets"

WORKER = r'''
import json, os, re, sys
from pathlib import Path
prompt = sys.argv[1]
control = Path(os.environ["CONTROL"])
calls = control / "calls"
calls.mkdir(exist_ok=True)
number = len(list(calls.iterdir())) + 1
(calls / f"{number:03}.txt").write_text(prompt)
for word in re.findall(r"WRITE (\S+)", prompt):
    if not (control / "lazy").exists():
        good = number > int((control / "bad_calls").read_text())
        Path(word).write_text("good" if good else "bad")
if (control / "touch").exists():
    Path((control / "touch").read_text()).write_text("changed")
if (control / "crash").exists():
    print("worker broke"); sys.exit(7)
print(json.dumps({"type": "text", "part": {"text": f"call {number}"}}))
print(json.dumps({"type": "step_finish", "part": {"cost": 0.25}}))
print("SECRET seen" if "MY_API_KEY" in os.environ else "clean")
'''

GLAB = r'''
import json, os, subprocess, sys
from pathlib import Path
control = Path(os.environ["CONTROL"])
words = sys.argv[1:]
saved = control / "requests.json"
requests = json.loads(saved.read_text()) if saved.exists() else {}
def git(*w, cwd):
    subprocess.run(["git", *w], cwd=cwd, check=True, capture_output=True)
if words[1] == "view":
    if words[2] not in requests: sys.exit(1)
    print(json.dumps({"state": requests[words[2]]}))
elif words[1] == "create":
    requests[words[words.index("--source-branch") + 1]] = "opened"
elif words[1] == "merge":
    if (control / "no_merge").exists():
        print("merge refused by the server"); sys.exit(1)
    work = control / "merger"
    if not work.exists():
        git("clone", "-q", str(control / "origin.git"), str(work), cwd=control)
    git("fetch", "-q", "origin", cwd=work)
    git("reset", "-q", "--keep", "origin/main", cwd=work)
    git("merge", "-q", "--no-ff", "-m", "Merge " + words[2], "origin/" + words[2], cwd=work)
    git("push", "-q", "origin", "HEAD:main", cwd=work)
    requests[words[2]] = "merged"
saved.write_text(json.dumps(requests))
'''

MAKE = r'''
repo=$1; name=$2-$3
[ -d "$repo/.worktrees/$name" ] || git -C "$repo" worktree add -q -b "$2/$3" "$repo/.worktrees/$name" origin/main >&2
echo "$repo/.worktrees/$name"
'''
REMOVE = r'''
name=$(echo "$2" | tr / -)
git -C "$1" worktree remove "$1/.worktrees/$name" && git -C "$1" branch -q -D "$2"
'''


class RunnerCase(unittest.TestCase):
    """A real git repo with a bare origin, and stand-ins for the outside tools."""

    def setUp(self):
        """Build the repository, the tools and the settings."""
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name).resolve()
        self.env = {**os.environ, "CONTROL": str(self.tmp), "MY_API_KEY": "x",
                    "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1",
                    "RUN_ALL_TICKETS_SETTINGS": str(self.tmp / "settings.json"),
                    **{f"GIT_{who}_{what}": value for who in ("AUTHOR", "COMMITTER")
                       for what, value in (("NAME", "Test"),
                                           ("EMAIL", "test@example.com"))}}
        for name in ("GIT_CONFIG_COUNT", "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
            self.env.pop(name, None)
        self.repo, self.state = self.tmp / "repo", self.tmp / "state"
        self.git("init", "-q", "--bare", "-b", "main", "origin.git", cwd=self.tmp)
        self.git("init", "-q", "--template=", "-b", "main", "repo", cwd=self.tmp)
        (self.repo / ".gitignore").write_text(".worktrees/\n.venv\n")
        (self.repo / "base.txt").write_text("good")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "Start")
        self.git("remote", "add", "origin", str(self.tmp / "origin.git"))
        self.git("push", "-q", "-u", "origin", "main")
        (self.repo / ".venv" / "bin").mkdir(parents=True)
        (self.repo / ".venv" / "bin" / "python3").symlink_to(sys.executable)
        for name, text in (("worker.py", WORKER), ("glab.py", GLAB),
                           ("make.sh", MAKE), ("remove.sh", REMOVE),
                           ("bad_calls", "0"), ("prompt.md",
                            "{{id}} {{worktree}}\n{{checks}}\n{{failure}}\n{{packet}}")):
            (self.tmp / name).write_text(text)
        packets = self.tmp / "packets"
        packets.mkdir()
        for name in ("a", "b1", "b2"):
            (packets / f"{name}.md").write_text(f"packet {name}: WRITE {name}.txt")
        self.cfg = {
            "paths": {"repo": str(self.repo), "state_dir": str(self.state),
                      "python_env": ".venv", "packets": "packets", "requirements": []},
            "limits": {"command_minutes": 1, "check_minutes": 1,
                       "failure_tail_chars": 2500, "merge_tries": 2,
                       "merge_wait_seconds": 0, "status_log_lines": 5,
                       "start_wait_seconds": 0.2, "parallel_checks": 2},
            "worker": {"command": [sys.executable, str(self.tmp / "worker.py"), "{prompt}"],
                       "model": "fake", "prompt_file": "prompt.md", "max_attempts": 3,
                       "retry_wait_seconds": 0, "timeout_minutes": 1,
                       "protected_paths": ["base.txt"],
                       "strip_env_containing": ["KEY"], "set_env": {},
                       "answers_env": "ANSWERS"},
            "gate": [{"name": "no bad file", "command":
                      "! grep -l bad *.txt && echo 'Ran 4 tests in 1s'",
                      "counts_tests": 4}],
            "audit": {"worktree_name": "end-audit", "checks": [
                {"name": "base is there", "command": "test -f base.txt"}]},
            "start_checks": [{"name": "echo", "command": "echo ready", "expect": "ready"}],
            "git": {"remote": "origin", "base_branch": "main", "branch_owner": "bot",
                    "commit_trailers": ["Agent: fake"]},
            "scripts": {"make_worktree": ["bash", str(self.tmp / "make.sh")],
                        "remove_worktree": ["bash", str(self.tmp / "remove.sh")],
                        "glab": [sys.executable, str(self.tmp / "glab.py")],
                        "publish_mirror": ["echo", "https://example.com/o/r/pull/7"],
                        "merge_mirror": ["echo"], "keep_awake": ["env"]},
            "tickets": [
                {"id": "T-1", "title": "First", "blocked_by": [], "packets": ["a.md"],
                 "acceptance": [{"name": "a exists", "command": "test -f a.txt"}],
                 "after_merge": [{"name": "host step", "command":
                                  'test -f a.txt && echo hi > "$RUN_STATE_DIR/host"'}]},
                {"id": "T-2", "title": "Second", "blocked_by": ["T-1"],
                 "packets": ["b1.md", "b2.md"],
                 "acceptance": [{"name": "b exists", "command":
                                 "test -f b1.txt && test -f b2.txt"}],
                 "left_for_owner": ["say yes"]}]}

    def git(self, *words, cwd=None):
        """Run git in the test repository."""
        done = subprocess.run(["git", *words], cwd=cwd or self.repo, env=self.env,
                              capture_output=True, text=True, check=True)
        return done.stdout.strip()

    def start(self, *words, code=0):
        """Save the settings, run the command and check its exit code."""
        (self.tmp / "settings.json").write_text(json.dumps(self.cfg))
        done = subprocess.run([sys.executable, str(START), *words], env=self.env,
                              capture_output=True, text=True, timeout=120)  # ssot-ok: test timeout
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        return done.stdout

    def calls(self):
        """Return the prompts the worker received."""
        folder = self.tmp / "calls"
        return [path.read_text() for path in sorted(folder.iterdir())] if folder.exists() else []

    def saved(self, name):
        """Return one ticket's saved record."""
        return json.loads((self.state / "state.json").read_text())["tickets"][name]

    def on_main(self):
        """Return the files on origin's main."""
        self.git("fetch", "-q", "origin")
        return self.git("ls-tree", "--name-only", "origin/main").splitlines()


class WholeRunTests(RunnerCase):
    """Runs from start to end."""

    def test_builds_in_order_merges_audits_and_cleans_up(self):
        """Two tickets, one of them in two parts, then a clean second run."""
        out = self.start("--foreground")
        self.assertIn("RUN COMPLETE", out)
        prompts = self.calls()
        self.assertEqual([re.search(r"packet (\w+)", p)[1] for p in prompts],
                         ["a", "b1", "b2"])
        self.assertTrue({"a.txt", "b1.txt", "b2.txt"} <= set(self.on_main()))
        self.assertIn("a.txt", os.listdir(self.repo))
        self.assertEqual((self.state / "host").read_text(), "hi\n")
        self.assertEqual(len(self.git("worktree", "list").splitlines()), 1)
        self.assertEqual(self.git("branch", "--format=%(refname:short)"), "main")
        self.assertIn("Agent: fake", self.git("log", "origin/main", "--format=%B"))
        receipt = (self.state / "receipts" / "T-2.md").read_text()
        for text in ("say yes", "cost $0.5", "pull/7", "call 3"):
            self.assertIn(text, receipt)
        report = (self.state / "audit-report.md").read_text()
        for text in ("every check passed", "T-1 | a exists", "stashes", "worktrees",
                     "side branches", "say yes"):
            self.assertIn(text, report)
        logs = "".join(p.read_text() for p in (self.state / "logs").glob("*.jsonl"))
        self.assertNotIn("SECRET seen", logs)
        main = self.git("rev-parse", "origin/main")
        self.assertIn("already done, skipped", self.start("--foreground"))
        self.assertEqual(len(self.calls()), 3)
        self.on_main()
        self.assertEqual(self.git("rev-parse", "origin/main"), main)

    def test_background_start_returns_and_finishes(self):
        """The plain command starts a run that finishes without its caller."""
        out = self.start()
        self.assertIn("You can walk away", out)
        for _ in range(300):  # ssot-ok: poll count
            if "Run: not active" in (status := self.start("--status")):
                break
            subprocess.run(["sleep", "0.2"], check=True)
        self.assertIn("RUN COMPLETE", status)
        self.assertIn("T-2  done", status)


class RetryAndStopTests(RunnerCase):
    """What happens when something fails."""

    def test_a_failed_check_goes_back_to_the_worker(self):
        """The next call holds the failure and the finished work is kept."""
        (self.tmp / "bad_calls").write_text("1")
        self.start("--foreground")
        first, second = self.calls()[:2]
        self.assertIn("first attempt", first)
        self.assertIn("failed at: no bad file", second)
        self.assertEqual(self.saved("T-1")["attempts"], 2)

    def test_stops_at_the_limit_then_resumes(self):
        """The stop names step, reason and command; a new start carries on."""
        (self.tmp / "bad_calls").write_text("3")
        out = self.start("--foreground", code=1)
        self.assertRegex(out, r"STOPPED at: no bad file\nWhy: 3 attempts used")
        self.assertIn(f"To carry on, run: {START}", out)
        self.assertEqual(self.on_main(), [".gitignore", "base.txt"])
        self.assertIn("STOPPED at", self.start("--status"))
        self.start("--foreground")
        self.assertIn("failed at: no bad file", self.calls()[3])
        self.assertEqual(self.saved("T-2")["step"], "done")

    def test_a_crash_between_parts_repeats_only_the_open_part(self):
        """Part one stays done when part two did not finish."""
        self.start("--mark-done", "T-1", "--commit", "HEAD")
        self.cfg["worker"]["max_attempts"] = 1
        self.cfg["tickets"][0]["acceptance"] = []
        (self.tmp / "packets" / "b2.md").write_text("packet b2: WRITE no/such/folder.txt")
        self.start("--foreground", code=1)
        self.assertEqual(self.saved("T-2")["packets_done"], ["b1.md"])
        (self.tmp / "packets" / "b2.md").write_text("packet b2: WRITE b2.txt")
        self.start("--foreground")
        self.assertEqual([re.search(r"packet (\w+)", p)[1] for p in self.calls()],
                         ["b1", "b2", "b2"])

    def test_merge_refusal_stops_and_resume_does_not_build_again(self):
        """A server refusal is shown; the next start only merges."""
        (self.tmp / "no_merge").touch()
        out = self.start("--foreground", code=1)
        self.assertIn("STOPPED at: merge\nWhy: merge refused by the server", out)
        self.assertEqual(self.saved("T-1")["step"], "built")
        (self.tmp / "no_merge").unlink()
        self.start("--foreground")
        self.assertEqual(len(self.calls()), 3)

    def test_main_moving_means_checking_again_without_a_worker(self):
        """Newer work on main is merged in and the gate runs once more."""
        (self.tmp / "no_merge").touch()
        self.start("--foreground", code=1)
        (self.tmp / "no_merge").unlink()
        other = self.tmp / "other"
        self.git("clone", "-q", str(self.tmp / "origin.git"), str(other), cwd=self.tmp)
        (other / "new.txt").write_text("good")
        self.git("add", ".", cwd=other)
        self.git("commit", "-q", "-m", "Other work", cwd=other)
        self.git("push", "-q", "origin", "main", cwd=other)
        self.assertIn("main moved", self.start("--foreground"))
        self.assertEqual(len(self.calls()), 3)
        self.assertTrue({"new.txt", "a.txt", "b2.txt"} <= set(self.on_main()))

    def test_worker_mistakes_are_refused(self):
        """No change, a protected file, and a crash each use up attempts."""
        for name, text, step in (("lazy", "", "worker"), ("touch", "base.txt",
                                 "protected files"), ("crash", "", "worker")):
            with self.subTest(name):
                (self.tmp / name).write_text(text)
                self.assertIn(f"STOPPED at: {step}", self.start("--foreground", code=1))
                (self.tmp / name).unlink()
                tree = self.repo / ".worktrees" / "bot-t-1"
                self.git("checkout", "-q", "--", ".", cwd=tree)

    def test_fewer_tests_than_main_is_a_failure(self):
        """A worker cannot pass by removing tests."""
        self.cfg["gate"][0]["counts_tests"] = 9
        self.assertIn("only 4 tests ran; main has 9", self.start("--foreground", code=1))

    def test_a_failed_audit_is_reported(self):
        """The report is written and the run ends with an error."""
        self.cfg["audit"]["checks"][0]["command"] = "echo gone; false"
        self.assertIn("STOPPED at: end audit", self.start("--foreground", code=1))
        self.assertIn("base is there | FAIL | gone",
                      (self.state / "audit-report.md").read_text())


class StateTests(RunnerCase):
    """Records, locks and start checks."""

    def test_mark_done_and_found_on_main_are_skipped(self):
        """Neither a recorded ticket nor one found on main is built."""
        (self.repo / "a.txt").write_text("good")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "First, by hand (T-1)")
        self.assertIn("STOPPED", self.start("--mark-done", "T-1", "--commit", "HEAD", code=1))
        self.git("push", "-q", "origin", "main")
        self.assertIn("already on main", self.start("--foreground"))
        self.assertEqual(len(self.calls()), 2)

    def test_only_one_run_at_a_time(self):
        """A second start says so and exits 3."""
        self.state.mkdir()
        holder = subprocess.Popen(
            [sys.executable, "-c", "import fcntl,sys,time; f=open(sys.argv[1],'a');"
             "fcntl.flock(f, fcntl.LOCK_EX); print('held', flush=True); time.sleep(60)",
             str(self.state / "lock")], stdout=subprocess.PIPE, text=True)
        self.addCleanup(holder.stdout.close)
        self.addCleanup(holder.wait)
        self.addCleanup(holder.kill)
        holder.stdout.readline()
        self.assertIn("already active", self.start("--foreground", code=3))
        self.assertIn("Run: active", self.start("--status"))

    def test_start_checks_name_every_problem(self):
        """A missing packet, a changed input and a wrong order stop the start."""
        self.cfg["tickets"][0]["inputs"] = [{"name": "x.md", "sha256": "0"}]
        self.cfg["tickets"][1]["packets"].append("gone.md")
        out = self.start(code=1)
        self.assertIn("missing input file", out)
        self.assertIn("missing packet gone.md", out)
        self.cfg["tickets"].reverse()
        self.assertIn("before its blockers", self.start(code=1))
        self.assertEqual(self.calls(), [])

    def test_help_has_the_four_parts(self):
        """--help tells a stranger what to do."""
        out = self.start("--help")
        for part in ("NAME", "PURPOSE", "USAGE", "RECOMMENDED NEXT STEP"):
            self.assertIn(part, out)


class RealSettingsTests(unittest.TestCase):
    """The settings and packets that ship with the repository."""

    def test_order_and_packets(self):
        """The order respects the blockers and each packet opens amnesiac."""
        sys.path.insert(0, str(ROOT))
        from runner import engine
        cfg = json.loads((ROOT / "runner" / "settings.json").read_text("utf-8"))
        for ticket in engine.ordered_tickets(cfg):
            for name in ticket["packets"]:
                text = (ROOT / "runner" / "packets" / name).read_text("utf-8")
                self.assertIn("**One next step:**", text, name)
        prompt = (ROOT / "runner" / cfg["worker"]["prompt_file"]).read_text("utf-8")
        self.assertEqual(set(re.findall(r"\{\{(\w+)\}\}", prompt)), {
            "id", "title", "worktree", "inputs", "checks", "failure", "packet"})


if __name__ == "__main__":
    unittest.main()
