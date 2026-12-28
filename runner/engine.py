"""NAME
  run-all-tickets: build every open ticket in order, then audit the result.

PURPOSE
  What this is: one command that builds each ticket with an AI worker, checks
  it, merges it, and moves to the next.
  Why it exists: nobody should have to watch, decide, or remember anything
  between tickets.
  Benefits: safe to stop, safe to start twice, and every step leaves a record.
  It never writes to Linear.

USAGE
  bin/run-all-tickets                start, or carry on from where it stopped
  bin/run-all-tickets --status       show progress and the last lines of the log
  bin/run-all-tickets --foreground   stay attached until the run ends
  bin/run-all-tickets --audit        run only the end audit
  bin/run-all-tickets --mark-done COA-N --commit SHA
                                     record a ticket that is already on main

  The run continues in the background after the start checks pass. Order,
  model, retries, and paths live in runner/settings.json.
  Exit codes: 0 done or started, 1 stopped with a reason, 2 wrong usage,
  3 another run is already active.

RECOMMENDED NEXT STEP
  Run: bin/run-all-tickets
"""
import argparse
import contextlib
import fcntl
import hashlib
import json
import os
import re
import shlex
import signal
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
START = HERE.parent / "bin" / "run-all-tickets"
SETTINGS_ENV = "RUN_ALL_TICKETS_SETTINGS"
STEPS = ("pending", "built", "merged", "mirrored", "installed", "done")


class Stop(Exception):
    """The run cannot go on. Carries the step and the plain reason."""

    def __init__(self, step, why):
        super().__init__(why)
        self.step, self.why = step, why.strip()


class GateFailure(Exception):
    """A check failed. The worker gets the text and tries again."""

    def __init__(self, step, why):
        super().__init__(why)
        self.step, self.why = step, why.strip()


def say(text):
    """Print one timestamped line."""
    print(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {text}", flush=True)


def expand(value):
    """Expand ~ in a path or a command word."""
    return os.path.expanduser(value) if value.startswith("~") else value


def write_atomic(path, text):
    """Replace a file in one step, so a crash never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(dir=path.parent)
    with os.fdopen(handle, "w", encoding="utf-8") as out:
        out.write(text)
        out.flush()
        os.fsync(out.fileno())
    os.replace(name, path)


def ordered_tickets(settings):
    """Return the tickets, after proving no ticket comes before its blockers."""
    seen = set()
    for ticket in settings["tickets"]:
        late = [name for name in ticket["blocked_by"] if name not in seen]
        if ticket["id"] in seen or late:
            raise Stop("settings", f"{ticket['id']} is listed twice, or before "
                       f"its blockers {late}. Fix the order in settings.json")
        seen.add(ticket["id"])
    return settings["tickets"]


class Runner:
    """One run over the ticket list. All values come from settings.json."""

    def __init__(self, settings_path):
        self.settings_path = Path(settings_path)
        self.cfg = json.loads(self.settings_path.read_text("utf-8"))
        self.tickets = ordered_tickets(self.cfg)
        paths = self.cfg["paths"]
        self.repo = Path(expand(paths["repo"]))
        self.dir = Path(expand(paths["state_dir"]))
        self.venv = self.repo / paths["python_env"]
        self.packets = self.settings_path.parent / paths["packets"]
        self.state_file = self.dir / "state.json"
        self.log_file = self.dir / "run.log"
        self.report_file = self.dir / "audit-report.md"
        self.state = {"tickets": {}}
        if self.state_file.exists():
            self.state = json.loads(self.state_file.read_text("utf-8"))
        self.children = set()

    # -------------------------------------------------------------- state

    def save(self):
        """Write the state to disk."""
        write_atomic(self.state_file, json.dumps(self.state, indent=2) + "\n")

    def record(self, ticket):
        """Return the saved record of one ticket."""
        return self.state["tickets"].setdefault(
            ticket["id"], {"step": "pending", "attempts": 0, "cost_usd": 0})

    def reached(self, ticket, step):
        """True when the ticket is already at or past a step."""
        return STEPS.index(self.record(ticket)["step"]) >= STEPS.index(step)

    def advance(self, ticket, step, **facts):
        """Save that a ticket reached a step."""
        self.record(ticket).update(step=step, **facts)
        self.save()

    @contextlib.contextmanager
    def lock(self):
        """Allow one run at a time. The lock ends with the process."""
        self.dir.mkdir(parents=True, exist_ok=True)
        with open(self.dir / "lock", "a+", encoding="utf-8") as handle:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise BlockingIOError("another run is active") from None
            yield

    # ----------------------------------------------------------- commands

    def clean_env(self):
        """Environment for workers and checks: no secrets, no live answers."""
        banned = self.cfg["worker"]["strip_env_containing"]
        env = {key: value for key, value in os.environ.items()
               if not any(word in key.upper() for word in banned)}
        env.update(self.cfg["worker"]["set_env"])
        env["PATH"] = f"{self.venv / 'bin'}{os.pathsep}{env['PATH']}"
        env["VIRTUAL_ENV"] = str(self.venv)
        return env

    def run(self, words, cwd=None, env=None, minutes=None, out=None):
        """Run a command; return (exit code, output). Kills it on a timeout."""
        minutes = minutes or self.cfg["limits"]["command_minutes"]
        with tempfile.TemporaryFile() as temp:
            sink = open(out, "wb") if out else temp
            child = None
            try:
                child = subprocess.Popen(
                    [expand(word) for word in words], cwd=cwd or self.repo,
                    env=env, stdin=subprocess.DEVNULL, stdout=sink,
                    stderr=subprocess.STDOUT, start_new_session=True)
                self.children.add(child)
                try:
                    code = child.wait(minutes * 60)
                except subprocess.TimeoutExpired:
                    self.kill(child)
                    code = "timeout"
            except OSError as exc:
                return 127, str(exc)
            finally:
                self.children.discard(child)
                if out:
                    sink.close()
            if out:
                text = Path(out).read_text("utf-8", errors="replace")
            else:
                temp.seek(0)
                text = temp.read().decode("utf-8", errors="replace")
        if code == "timeout":
            text += f"\nStopped after {minutes} minutes."
        return code, text

    @staticmethod
    def kill(child):
        """End a command and everything it started."""
        if child.poll() is None:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(child.pid, signal.SIGTERM)
            try:
                child.wait(10)
            except subprocess.TimeoutExpired:
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(child.pid, signal.SIGKILL)
                child.wait()

    def must(self, step, words, cwd=None):
        """Run a command that has to work; stop the run when it does not."""
        code, text = self.run(words, cwd=cwd)
        if code != 0:
            raise Stop(step, f"`{' '.join(words)}` ended with {code}:\n"
                       f"{self.tail(text)}")
        return text.strip()

    def git(self, *words, cwd=None, step="git"):
        """Run git and return its output."""
        return self.must(step, ["git", *words], cwd=cwd)

    def git_ok(self, *words, cwd=None):
        """True when a git question is answered with yes."""
        return self.run(["git", *words], cwd=cwd)[0] == 0

    def tail(self, text):
        """Keep the end of long output, where the failure is."""
        return text.strip()[-self.cfg["limits"]["failure_tail_chars"]:]

    @property
    def main(self):
        """The remote main branch, as git names it here."""
        return f"{self.cfg['git']['remote']}/{self.cfg['git']['base_branch']}"

    def fetch(self):
        """Refresh the remote main branch."""
        git = self.cfg["git"]
        self.git("fetch", "--quiet", git["remote"], git["base_branch"], step="fetch")

    # ------------------------------------------------------- start checks

    def preflight(self):
        """Check everything the run needs before any work starts."""
        problems = []
        scripts = self.cfg["scripts"]
        needed = [self.repo, *(Path(expand(scripts[key][-1])) for key in
                               ("make_worktree", "remove_worktree"))]
        problems += [f"missing {path}" for path in needed if not path.exists()]
        for ticket in self.tickets:
            if not self.reached(ticket, "built"):
                problems += [f"missing packet {name}" for name in ticket["packets"]
                             if not (self.packets / name).is_file()]
                for item in ticket.get("inputs", []):
                    path = self.dir / "inputs" / item["name"]
                    if not path.is_file():
                        problems.append(f"missing input file {path}")
                    elif hashlib.sha256(path.read_bytes()).hexdigest() != item["sha256"]:
                        problems.append(f"input file {path} was changed")
        for check in self.cfg["start_checks"]:
            code, text = self.run(["bash", "-c", check["command"]])
            if code != 0 or check.get("expect", "") not in text:
                problems.append(f"{check['name']}: {self.tail(text)[-300:]}")  # ssot-ok: output tail length
        if problems:
            raise Stop("start checks", "\n".join(problems))
        self.fetch()
        if "first_status" not in self.state:
            self.state["first_status"] = self.checkout_status()
            self.save()
        say(f"start checks passed; {len(self.tickets)} tickets in order")

    def checkout_status(self):
        """Uncommitted items in the main checkout."""
        code, text = self.run(["git", "status", "--porcelain"])
        return text.splitlines() if code == 0 else [text]

    def prepare_python(self, cwd):
        """Install the pinned packages when a requirements file changed."""
        files = [Path(cwd) / name for name in self.cfg["paths"]["requirements"]]
        files = [path for path in files if path.is_file()]
        if not files:
            return
        stamp = hashlib.sha256(b"".join(p.read_bytes() for p in files)).hexdigest()
        if self.state.get("python_stamp") == stamp and self.venv.exists():
            return
        python = self.venv / "bin" / "python3"
        if not python.exists():
            self.must("python setup", [sys.executable, "-m", "venv", str(self.venv)])
        words = [str(python), "-m", "pip", "install", "--quiet",
                 "--disable-pip-version-check"]
        for path in files:
            words += ["-r", str(path)]
        code, text = self.run(words)
        if code != 0:
            raise GateFailure("python setup", self.tail(text))
        self.state["python_stamp"] = stamp
        self.save()
        say("python packages match the requirements files")

    # -------------------------------------------------------- one ticket

    def already_on_main(self, ticket):
        """Find a ticket's commit on main when the state does not know it."""
        text = self.git("log", self.main, "--no-merges", "--format=%H %s")
        for line in text.splitlines():
            if line.endswith(f"({ticket['id']})"):
                return line.split(" ", 1)[0]
        return None

    def build_ticket(self, ticket):
        """Take one ticket from its saved step to done."""
        name = ticket["id"]
        if self.reached(ticket, "done"):
            say(f"{name}: already done, skipped")
            return
        if self.record(ticket)["step"] == "pending":
            found = self.already_on_main(ticket)
            if found:
                self.advance(ticket, "done", commit=found, source="found on main")
                self.write_receipt(ticket)
                say(f"{name}: already on main at {found[:7]}, skipped")
                return
        say(f"{name}: {ticket['title']}")
        for _ in range(self.cfg["limits"]["merge_tries"]):
            if not self.reached(ticket, "built"):
                self.do_build(ticket)
            if self.reached(ticket, "merged") or self.do_merge(ticket):
                break
        else:
            raise Stop("merge", "main kept moving while this ticket was checked")
        for step, action in (("mirrored", self.do_mirror),
                             ("installed", self.do_after_merge)):
            if not self.reached(ticket, step):
                action(ticket)
        self.do_cleanup(ticket)
        self.advance(ticket, "done", finished=f"{datetime.now():%Y-%m-%d %H:%M}")
        self.write_receipt(ticket)
        say(f"{name}: done")

    def worktree(self, ticket):
        """Make, or find again, the ticket's own worktree."""
        code, text = self.run([*self.cfg["scripts"]["make_worktree"], str(self.repo),
                               self.cfg["git"]["branch_owner"], ticket["id"].lower()])
        lines = [Path(line) for line in text.splitlines() if line.startswith("/")]
        if code != 0 or not lines or not lines[-1].is_dir():
            raise Stop("make worktree", self.tail(text))
        return lines[-1]

    def do_build(self, ticket):
        """Worker, checks, commit. Repeat with the failure text up to the limit."""
        rec, worker = self.record(ticket), self.cfg["worker"]
        tree = self.worktree(ticket)
        rec.update(worktree=str(tree),
                   branch=self.git("branch", "--show-current", cwd=tree))
        if not self.changed_files(tree):
            rec.pop("packets_done", None)
            rec.pop("failure", None)
        failure = rec.get("failure")
        for number in range(1, worker["max_attempts"] + 1):
            rec["attempts"] += 1
            self.save()
            say(f"{ticket['id']}: worker attempt {number} of {worker['max_attempts']}")
            try:
                self.prepare_python(tree)
                self.work(ticket, tree, failure)
                self.check_changes(tree)
                self.sync_with_main(tree)
                self.prepare_python(tree)
                tests = self.gate(ticket, tree)
                self.commit(ticket, tree)
                rec.pop("failure", None)
                self.advance(ticket, "built", tests=tests,
                             commit=self.git("rev-parse", "HEAD", cwd=tree))
                return
            except GateFailure as exc:
                failure = {"step": exc.step, "why": exc.why}
                rec["failure"] = failure
                self.save()
                say(f"{ticket['id']}: {exc.step} failed\n{exc.why[-1500:]}")
                if number < worker["max_attempts"]:
                    time.sleep(worker["retry_wait_seconds"])
        raise Stop(failure["step"], f"{worker['max_attempts']} attempts used. "
                   f"Last failure:\n{failure['why']}")

    def work(self, ticket, tree, failure):
        """Run each unfinished packet once, or send a failure back.

        With nothing unfinished and no failure (main moved after the checks),
        the saved work only needs the checks again, so no worker is called.
        """
        rec = self.record(ticket)
        left = [name for name in ticket["packets"] if name not in rec.get("packets_done", [])]
        for name in left:
            self.call_worker(ticket, tree, [name], failure)
            rec.setdefault("packets_done", []).append(name)
            self.save()
            failure = None
        if not left and failure:
            self.call_worker(ticket, tree, ticket["packets"], failure)

    def call_worker(self, ticket, tree, packets, failure):
        """Give packets to the AI worker and wait for it to finish."""
        rec, worker = self.record(ticket), self.cfg["worker"]
        prompt = (self.settings_path.parent / worker["prompt_file"]).read_text("utf-8")
        inputs = "\n".join(f"- {self.dir / 'inputs' / item['name']}"
                           for item in ticket.get("inputs", [])) or "- none"
        values = {
            "id": ticket["id"], "title": ticket["title"], "worktree": str(tree),
            "inputs": inputs,
            "checks": "\n".join(f"- {check['command']}" for check in self.checks(ticket)),
            "packet": "\n\n".join((self.packets / name).read_text("utf-8")
                                  for name in packets),
            "failure": "This is the first attempt." if not failure else
            f"An earlier attempt failed at: {failure['step']}\n"
            f"Its work is still in this folder. Fix this first:\n\n{failure['why']}",
        }
        prompt = re.sub(r"\{\{(\w+)\}\}", lambda m: values[m[1]], prompt)
        base = self.dir / "logs" / f"{ticket['id']}-{rec['attempts']}-{packets[0][:-3]}"
        write_atomic(Path(f"{base}.prompt.md"), prompt)
        fill = {"model": worker["model"], "prompt": prompt,
                "title": f"{ticket['id']} attempt {rec['attempts']}"}
        words = [fill[word[1:-1]] if word.strip("{}") in fill and word[0] == "{"
                 else word for word in worker["command"]]
        code, text = self.run(words, cwd=tree, env=self.clean_env(),
                              minutes=worker["timeout_minutes"],
                              out=Path(f"{base}.jsonl"))
        events = []
        for line in text.splitlines():
            with contextlib.suppress(json.JSONDecodeError):
                events.append(json.loads(line))
        parts = [e.get("part") or {} for e in events if isinstance(e, dict)]
        rec["cost_usd"] = round(rec["cost_usd"] + sum(
            part.get("cost") or 0 for part in parts), 4)
        words_said = [part["text"] for part in parts if part.get("text")]
        rec["worker_said"] = self.tail(words_said[-1]) if words_said else ""
        self.save()
        if code != 0:
            raise GateFailure("worker", f"the worker ended with {code}:\n"
                              f"{self.tail(text)}")
        say(f"{ticket['id']}: worker finished {', '.join(packets)}, "
            f"${rec['cost_usd']} so far")

    def changed_files(self, tree):
        """Files that differ from the point where the branch left main."""
        base = self.git("merge-base", "HEAD", self.main, cwd=tree)
        changed = set(self.git("diff", "--name-only", base, cwd=tree).splitlines())
        return changed | set(self.git("ls-files", "-o", "--exclude-standard",
                                      cwd=tree).splitlines())

    def check_changes(self, tree):
        """Refuse an empty result, or an edit to a file workers must not touch."""
        changed = self.changed_files(tree)
        if not changed:
            raise GateFailure("worker", "no file was changed. Do the packet's steps.")
        barred = [name for name in sorted(changed) if any(
            name == path or name.startswith(path.rstrip("/") + "/")
            for path in self.cfg["worker"]["protected_paths"])]
        if barred:
            raise GateFailure("protected files", "undo your changes to: "
                              + ", ".join(barred))

    def sync_with_main(self, tree):
        """Bring in work that reached main after this branch began."""
        self.fetch()
        if self.git_ok("merge-base", "--is-ancestor", self.main, "HEAD", cwd=tree):
            return
        if self.git("status", "--porcelain", cwd=tree):
            message = self.commit_words(None, "Save work before syncing with main")
            self.git("add", "--all", cwd=tree)
            code, text = self.run(["git", "commit", "--quiet", "-m", message],
                                  cwd=tree, env=self.git_env())
            if code != 0:
                raise GateFailure("commit", self.tail(text))
        code, text = self.run(["git", "merge", "--no-edit", self.main], cwd=tree)
        if code != 0:
            self.run(["git", "merge", "--abort"], cwd=tree)
            raise Stop("sync with main", f"main moved and does not merge cleanly "
                       f"into {tree}:\n{self.tail(text)}")
        say("brought in newer work from main")

    def checks(self, ticket):
        """Every check a ticket must pass: the shared gate, then its own."""
        return [*self.cfg["gate"], *ticket["acceptance"]]

    def run_checks(self, checks, cwd, log):
        """Run checks side by side; yield (check, code, output) in order."""
        with ThreadPoolExecutor(self.cfg["limits"]["parallel_checks"]) as pool:
            jobs = [pool.submit(self.check, check, cwd, f"{log}.{number}.txt")
                    for number, check in enumerate(checks)]
            for check, job in zip(checks, jobs):
                yield (check, *job.result())

    def gate(self, ticket, tree):
        """Run every check; return the test count."""
        tests, failures = None, []
        log = self.dir / "logs" / f"{ticket['id']}-{self.record(ticket)['attempts']}.gate"
        for check, code, text in self.run_checks(self.checks(ticket), tree, log):
            why = ""
            if code != 0:
                why = f"`{check['command']}` ended with {code}:\n{self.tail(text)}"
            elif check.get("counts_tests"):
                found = re.findall(r"^Ran (\d+) tests?", text, re.M)
                tests = int(found[-1]) if found else 0
                before = self.state.get("tests_on_main", check["counts_tests"])
                if tests < before:
                    why = (f"only {tests} tests ran; main has {before}. "
                           "Restore the missing tests.")
            say(f"{ticket['id']}: {'FAILED' if why else 'passed'} {check['name']}"
                + (f" ({tests} tests)" if check.get("counts_tests") else ""))
            if why:
                failures.append((check["name"], why))
        if failures:
            raise GateFailure(", ".join(name for name, _ in failures),
                              "\n\n".join(why for _, why in failures))
        return tests

    def check(self, check, cwd, log):
        """Run one check command with temporary answers only."""
        with tempfile.TemporaryDirectory(prefix="run-all-tickets-") as answers:
            env = self.clean_env()
            env[self.cfg["worker"]["answers_env"]] = answers
            Path(log).parent.mkdir(parents=True, exist_ok=True)
            return self.run(["bash", "-c", check["command"]], cwd=cwd, env=env,
                            minutes=self.cfg["limits"]["check_minutes"], out=log)

    def git_env(self):
        """Environment for commits: the pinned Python first, for the hooks."""
        return {**os.environ,
                "PATH": f"{self.venv / 'bin'}{os.pathsep}{os.environ['PATH']}"}

    def commit_words(self, ticket, subject=None):
        """Build the commit message."""
        subject = subject or f"{ticket['title']} ({ticket['id']})"
        return "\n".join([subject, "", *self.cfg["git"]["commit_trailers"]])

    def commit(self, ticket, tree):
        """Commit what passed. A refusal by a commit hook goes to the worker."""
        self.git("add", "--all", cwd=tree)
        if self.git_ok("diff", "--cached", "--quiet", cwd=tree):
            subjects = self.git("log", f"{self.main}..HEAD", "--no-merges",
                                "--format=%s", cwd=tree).splitlines()
            if any(line.endswith(f"({ticket['id']})") for line in subjects):
                return
            words = ["git", "commit", "--quiet", "--allow-empty", "-m"]
        else:
            words = ["git", "commit", "--quiet", "-m"]
        code, text = self.run([*words, self.commit_words(ticket)], cwd=tree,
                              env=self.git_env())
        if code != 0:
            raise GateFailure("commit", self.tail(text))
        say(f"{ticket['id']}: committed")

    # ------------------------------------------------- merge and publish

    def merge_request(self, branch, tree):
        """Return the merge request of a branch, or None."""
        code, text = self.run([*self.cfg["scripts"]["glab"], "mr", "view", branch,
                               "--output", "json"], cwd=tree)
        with contextlib.suppress(json.JSONDecodeError):
            if code == 0:
                return json.loads(text)
        return None

    def do_merge(self, ticket):
        """Push the branch and merge it through a GitLab merge request.

        Returns False when main moved, so the ticket is checked again on top.
        """
        rec, git = self.record(ticket), self.cfg["git"]
        commit = rec["commit"]
        self.fetch()
        if not self.git_ok("merge-base", "--is-ancestor", commit, self.main):
            tree = Path(rec["worktree"])
            if not self.git_ok("merge-base", "--is-ancestor", self.main, commit):
                self.advance(ticket, "pending")
                say(f"{ticket['id']}: main moved; checking again on top of it")
                return False
            glab = self.cfg["scripts"]["glab"]
            self.git("push", "--quiet", "--set-upstream", git["remote"],
                     rec["branch"], cwd=tree, step="push")
            request = self.merge_request(rec["branch"], tree)
            if not request or request.get("state") != "opened":
                text = (f"Builds {ticket['id']}.\n\nChecks passed before this was "
                        "opened:\n\n" + "\n".join(
                            f"- `{check['command']}`" for check in self.checks(ticket)))
                self.must("open merge request", [
                    *glab, "mr", "create", "--source-branch", rec["branch"],
                    "--target-branch", git["base_branch"], "--title",
                    f"{ticket['title']} ({ticket['id']})", "--description", text,
                    "--remove-source-branch", "--yes"], cwd=tree)
            for attempt in range(self.cfg["limits"]["merge_tries"]):
                code, text = self.run([
                    *glab, "mr", "merge", rec["branch"], "--auto-merge=false",
                    "--remove-source-branch", "--sha", commit, "--yes"], cwd=tree)
                self.fetch()
                if self.git_ok("merge-base", "--is-ancestor", commit, self.main):
                    break
                time.sleep(self.cfg["limits"]["merge_wait_seconds"] * (attempt + 1))
            else:
                raise Stop("merge", self.tail(text))
        self.state["tests_on_main"] = rec["tests"]
        self.advance(ticket, "merged", main=self.git("rev-parse", self.main))
        say(f"{ticket['id']}: merged to {git['base_branch']}")
        return True

    def do_mirror(self, ticket):
        """Publish main to the public mirror through its own pull request."""
        rec = self.record(ticket)
        link = self.publish(rec)
        self.advance(ticket, "mirrored", mirror=link)
        say(f"{ticket['id']}: mirror is up to date ({link})")

    def publish(self, rec):
        """Open the mirror pull request once, then merge it."""
        scripts = self.cfg["scripts"]
        link = rec.get("open_mirror_request")
        if not link:
            text = self.must("publish to mirror", scripts["publish_mirror"])
            found = re.findall(r"https://\S+/pull/\d+", text)
            if not found:
                return "no change to publish"
            link = rec["open_mirror_request"] = found[-1]
            self.save()
        self.must("merge on mirror", [*scripts["merge_mirror"], link])
        rec.pop("open_mirror_request")
        self.save()
        return link

    def do_after_merge(self, ticket):
        """Update the main checkout, then run the ticket's steps on this machine."""
        self.update_checkout()
        env = {**self.clean_env(), "MAIN_CHECKOUT": str(self.repo),
               "RUN_STATE_DIR": str(self.dir)}
        for item in ticket.get("after_merge", []):
            code, text = self.run(["bash", "-c", item["command"]],
                                  env=env)
            if code != 0:
                raise Stop(item["name"], self.tail(text))
            say(f"{ticket['id']}: {item['name']}: done")
        self.advance(ticket, "installed")

    def do_cleanup(self, ticket):
        """Remove the worktree and its merged branch."""
        rec = self.record(ticket)
        if Path(rec["worktree"]).exists():
            self.must("remove worktree", [*self.cfg["scripts"]["remove_worktree"],
                                          str(self.repo), rec["branch"]])

    def update_checkout(self):
        """Fast-forward the main checkout unless it holds edits that would clash."""
        base = self.cfg["git"]["base_branch"]
        if self.git("branch", "--show-current") != base:
            say(f"main checkout is not on {base}; left as it is")
            return
        code, text = self.run(["git", "merge", "--ff-only", "--quiet", self.main])
        say("main checkout is up to date" if code == 0 else
            f"main checkout left as it is: {self.tail(text)[-300:]}")  # ssot-ok: output tail length

    def write_receipt(self, ticket):
        """Write the ticket's one receipt file."""
        rec = self.record(ticket)
        left = "\n".join(f"- {line}" for line in ticket.get("left_for_owner", []))
        checks = "\n".join(f"- `{check['command']}`" for check in self.checks(ticket))
        write_atomic(self.dir / "receipts" / f"{ticket['id']}.md", f"""\
# {ticket['id']}: {ticket['title']}

- Commit: {rec.get('commit')}
- Main after merge: {rec.get('main', 'see the commit')}
- Mirror: {rec.get('mirror', 'covered by the next publish')}
- Built by: {rec.get('source', 'the runner')}
- Worker attempts: {rec['attempts']}, cost ${rec['cost_usd']}
- Tests on this commit: {rec.get('tests', 'not run by the runner')}

## Checks in this ticket's gate

{checks}

## Left for the owner

{left or '- nothing'}

## What the worker said last

{rec.get('worker_said') or 'No worker was used.'}
""")

    # --------------------------------------------------------- end audit

    def audit(self):
        """Check main once more from a fresh worktree; write one report."""
        say("end audit started")
        self.fetch()
        name = self.cfg["audit"]["worktree_name"]
        owner = self.cfg["git"]["branch_owner"]
        remove = [*self.cfg["scripts"]["remove_worktree"], str(self.repo),
                  f"{owner}/{name}"]
        if self.git_ok("rev-parse", "--verify", f"refs/heads/{owner}/{name}"):
            self.must("audit worktree", remove)
        tree = self.worktree({"id": name})
        rows, sha = [], self.git("rev-parse", "HEAD", cwd=tree)
        try:
            self.prepare_python(tree)
            checks = [("all", check) for check in
                      [*self.cfg["gate"], *self.cfg["audit"]["checks"]]]
            checks += [(ticket["id"], check) for ticket in self.tickets
                       for check in ticket["acceptance"]]
            results = self.run_checks([check for _, check in checks], tree,
                                      self.dir / "logs" / "audit")
            for (owner_id, _), (check, code, text) in zip(checks, results):
                last = (text.strip().splitlines() or [""])[-1][:200]
                rows.append((owner_id, check["name"], code == 0, last))
                say(f"audit: {owner_id} {check['name']}: "
                    + ("pass" if code == 0 else "FAIL"))
        finally:
            self.must("audit worktree", remove)
        rows += self.four_point_check()
        self.write_report(sha, rows)
        failed = [row for row in rows if not row[2]]
        if failed:
            raise Stop("end audit", f"{len(failed)} checks failed. "
                       f"Read {self.report_file}")
        say(f"end audit passed; report: {self.report_file}")

    def four_point_check(self):
        """Status, stashes, worktrees, and side branches."""
        known = set(self.state.get("first_status", []))
        now = [line for line in self.checkout_status() if line not in known]
        stashes = self.git("stash", "list").splitlines()
        trees = [line.split(" ", 1)[1] for line in self.git(
            "worktree", "list", "--porcelain").splitlines()
            if line.startswith("worktree ")][1:]
        for tree in trees:
            code, text = self.run(["git", "status", "--porcelain"], cwd=tree)
            now += [f"{tree}: {line}" for line in text.splitlines()]
        self.git("fetch", "--quiet", "--prune", self.cfg["git"]["remote"])
        branches = [line for line in self.git(
            "for-each-ref", "--no-merged", self.main, "--format=%(refname:short)",
            "refs/heads", f"refs/remotes/{self.cfg['git']['remote']}").splitlines()]
        kept = f" (already there at the start: {', '.join(sorted(known))})" if known else ""
        return [
            ("commit check", "status", not now, ("; ".join(now) or "clean") + kept),
            ("commit check", "stashes", not stashes, "; ".join(stashes) or "none"),
            ("commit check", "worktrees", not trees, "; ".join(trees) or "none left"),
            ("commit check", "side branches", not branches,
             "; ".join(branches) or "none unmerged"),
        ]

    def write_report(self, sha, rows):
        """Write the audit report."""
        table = "\n".join(
            f"| {who} | {what} | {'pass' if ok else 'FAIL'} | "
            f"{note.replace('|', '/')} |" for who, what, ok, note in rows)
        left = "\n".join(f"- {ticket['id']}: {line}" for ticket in self.tickets
                         for line in ticket.get("left_for_owner", []))
        cost = sum(rec["cost_usd"] for rec in self.state["tickets"].values())
        failed = sum(not row[2] for row in rows)
        write_atomic(self.report_file, f"""\
# End audit

- Result: {'every check passed' if not failed else f'{failed} checks FAILED'}
- Main at: {sha}
- Written: {datetime.now():%Y-%m-%d %H:%M}
- Worker cost: ${cost:.2f}

| Ticket | Check | Result | Last line |
| --- | --- | --- | --- |
{table}

## Left for the owner

{left or '- nothing'}
""")

    # --------------------------------------------------------- whole run

    def run_all(self):
        """Build every ticket, then audit."""
        self.preflight()
        for ticket in self.tickets:
            self.build_ticket(ticket)
        self.audit()
        say("RUN COMPLETE")

    def mark_done(self, name, commit):
        """Record a ticket that someone else already merged."""
        match = [ticket for ticket in self.tickets if ticket["id"] == name]
        if not match:
            raise Stop("mark done", f"{name} is not in {self.settings_path}")
        self.fetch()
        sha = self.git("rev-parse", "--verify", f"{commit}^{{commit}}")
        if not self.git_ok("merge-base", "--is-ancestor", sha, self.main):
            raise Stop("mark done", f"{sha[:7]} is not on {self.main}")
        self.advance(match[0], "done", commit=sha, source="built before the run")
        self.write_receipt(match[0])
        say(f"{name}: recorded as done at {sha[:7]}")

    def show_status(self):
        """Print progress from the saved state."""
        try:
            with self.lock():
                print("Run: not active")
        except BlockingIOError:
            print("Run: active")
        for ticket in self.tickets:
            rec = self.state["tickets"].get(ticket["id"], {"step": "pending"})
            print(f"  {ticket['id']}  {rec['step']:<9} {ticket['title']}")
        if self.state.get("stopped"):
            print(f"\n{self.state['stopped']}")
        if self.log_file.exists():
            lines = self.log_file.read_text("utf-8", errors="replace").splitlines()
            print("\nLast log lines:")
            print("\n".join(lines[-self.cfg["limits"]["status_log_lines"]:]))
        print(f"\nNext step: {'wait, then run this again' if self.active() else START}")

    def active(self):
        """True while another process holds the lock."""
        try:
            with self.lock():
                return False
        except BlockingIOError:
            return True

    def guarded(self, action):
        """Run an action under the lock and explain any stop."""
        def ended(number, _frame):
            for child in list(self.children):
                self.kill(child)
            raise Stop("interrupted", f"received signal {number}")
        for number in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            signal.signal(number, ended)
        with self.lock():
            self.state.pop("stopped", None)
            try:
                action()
                self.save()
                return 0
            except (Stop, GateFailure) as exc:
                text = (f"STOPPED at: {exc.step}\nWhy: {exc.why}\n"
                        f"To carry on, run: {shlex.quote(str(START))}")
                self.state["stopped"] = text
                self.save()
                say(text)
                return 1

    def detach(self):
        """Carry on in the background and say where to look."""
        self.dir.mkdir(parents=True, exist_ok=True)
        with open(self.log_file, "ab") as log:
            child = subprocess.Popen(
                [*self.cfg["scripts"]["keep_awake"], sys.executable, str(START),
                 "--foreground"], cwd=self.repo, stdin=subprocess.DEVNULL,
                stdout=log, stderr=log, start_new_session=True)
        time.sleep(self.cfg["limits"]["start_wait_seconds"])
        if child.poll() is not None:
            print(self.log_file.read_text("utf-8")[-2000:])
            return child.returncode
        print(f"STARTED (process {child.pid}). You can walk away.\n"
              f"Progress: {START} --status\nLog: {self.log_file}\n"
              f"Receipts: {self.dir / 'receipts'}\n"
              f"Final report: {self.report_file}")
        return 0


def main(argv=None) -> int:
    """Read the command line and act."""
    parser = argparse.ArgumentParser(
        prog="run-all-tickets", description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--status", action="store_true")
    mode.add_argument("--foreground", action="store_true")
    mode.add_argument("--audit", action="store_true")
    mode.add_argument("--mark-done", metavar="COA-N")
    parser.add_argument("--commit", metavar="SHA")
    args = parser.parse_args(argv)
    if bool(args.mark_done) != bool(args.commit):
        parser.error("--mark-done and --commit go together")
    try:
        runner = Runner(os.environ.get(SETTINGS_ENV) or HERE / "settings.json")
        if args.status:
            runner.show_status()
            return 0
        if args.mark_done:
            return runner.guarded(
                lambda: runner.mark_done(args.mark_done, args.commit))
        if args.audit:
            return runner.guarded(runner.audit)
        if args.foreground:
            return runner.guarded(runner.run_all)
        code = runner.guarded(runner.preflight)
        return code or runner.detach()
    except BlockingIOError:
        print(f"Another run is already active. See: {START} --status")
        return 3
    except Stop as exc:
        print(f"STOPPED at: {exc.step}\nWhy: {exc.why}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
