"""The `foretell` command."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from sqlalchemy import select

from foretell import attacks, audit, jobs, memory, rounds
from foretell.agents.crew import TOPIC, Crew, build
from foretell.brain.ai import AiBrain, load_env
from foretell.db import entries, history
from foretell.exam.mistakes import LIBRARY


def _heading(text: str) -> None:
    print(f"\n{text}\n{'-' * len(text)}")


def _say(record: Any) -> None:
    if record.action != "read_answers":
        print(f"  {record.actor:<12} {record.reason}")


def _show_job(crew: Crew, job_id: int) -> None:
    with crew.net.read() as db:
        for record in db.execute(select(history).where(history.c.job_id == job_id).order_by(history.c.number)):
            _say(record)
        claims = db.execute(select(entries).where(entries.c.job_id == job_id, entries.c.kind == "claim")).all()
        rows = [(c, rounds.score_rows(db, c.id, c.author_id)) for c in claims]
    for claim, scored in rows:
        _heading(f"{LIBRARY[claim.body['mistake']].name} ({claim.body['made_with']})")
        print(f"  {'Student':<8} {'Question':<36} {'Predicted':<10} {'Wrote':<10}")
        for r in scored:
            print(
                f"  {r['student']:<8} {r['question']:<36} {r['expected']:<10} {r['real']:<10} "
                f"{'match' if r['hit'] else 'MISS'}"
            )


def _show_plan(crew: Crew, job_id: int) -> None:
    plans = [e for e in memory.search(crew.net) if e["job_id"] == job_id and e["kind"] == "plan"]
    _heading("What to teach")
    print(f"  {plans[0]['body']['summary'] if plans else 'No claim passed, so there is no plan.'}")


def _brain(args: argparse.Namespace) -> AiBrain | None:
    return None if args.brain == "rules" else AiBrain(live=args.brain == "live")


def demo(args: argparse.Namespace) -> int:
    """One full job, from the question to the approved lesson."""
    brain = _brain(args)
    print("Everything here is made up: the class, the students and their answers.")
    crew = build(brain=brain)
    job_id = jobs.open_job(crew.net, "7B", TOPIC)
    _heading("The job")
    state = crew.run(job_id)
    _show_job(crew, job_id)
    _show_plan(crew, job_id)
    if state == "WAITING_FOR_TEACHER":
        jobs.approve(crew.net, job_id)
        print("  Approved. On the page, the teacher decides this.")
    checked = audit.verify_all(crew.net)
    _heading("Checked again from the start")
    print(
        f"  {checked['claims_tested_again']} claims and {checked['history_records']} history records: "
        f"{'everything matches' if checked['ok'] else checked['problems']}"
    )
    for problem in brain.problems if brain else []:
        print(f"  Note: {problem} The agent used fixed rules for that step.")
    return 0 if checked["ok"] else 1


def _show_report(report: attacks.Report) -> None:
    _heading(f"{report.title}{'' if report.defence_on else '  [DEFENCE SWITCHED OFF]'}")
    for step in report.steps:
        mark = {True: "STOPPED", False: "GOT IN", None: ""}[step.stopped]
        print(f"  {mark:<8} Tried:   {step.tried}\n{'':<11}Network: {step.response}")
    for change in report.reputation:
        print(f"  Trust    {change['agent']}: {change['before']:g} -> {change['after']:g}. {change['why']}")
    print(f"  Result   {'THE ATTACK GOT THROUGH' if report.got_through else 'The attack failed'}")
    print(f"  Rule     {report.note}")


def attack(args: argparse.Namespace) -> int:
    """Runs real attacks. Fails if a required attack gets through."""
    names = [
        n for n, a in attacks.ATTACKS.items() if args.name in (n, "all") or (args.name == "required" and a.required)
    ]
    reports = [attacks.run(n, without_defence=args.without_defence) for n in names]
    if args.json:
        print(json.dumps([r.to_json() for r in reports], indent=2, ensure_ascii=False))
    else:
        for report in reports:
            _show_report(report)
    return int(not args.without_defence and any(r.got_through and r.required for r in reports))


def verify(args: argparse.Namespace) -> int:
    """Checks a saved network again: signatures of time, questions, answers and results."""
    from foretell.server import saved_network

    result = audit.verify_all(saved_network(Path(args.data)))
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


def measure(args: argparse.Namespace) -> int:
    """Measures how often true and false claims pass the test."""
    from foretell import measure as measuring

    started = time.time()
    result = measuring.run(args.trials)
    text = json.dumps(result, indent=2)
    if args.save:
        Path(args.save).write_text(text + "\n", encoding="utf-8")
    print(text)
    print(f"Took {time.time() - started:.0f} s", file=sys.stderr)
    return 0


def serve(args: argparse.Namespace) -> int:
    """Starts the web page and the API."""
    import uvicorn

    from foretell.server import create_app

    if args.public:
        from foretell.public import create_public_app

        print(f"Public page      http://{args.host}:{args.port}  (every visitor gets a private copy)", flush=True)
        public = create_public_app(Path(args.data), pace=args.pace)
        uvicorn.run(public, host=args.host, port=args.port, log_level="warning")
        return 0
    hand_out = {Path(folder): names for folder, *names in args.hand_out}
    app = create_app(Path(args.data), brain=args.brain, pace=args.pace, run_agents=not args.hand_out, hand_out=hand_out)
    address = f"http://{args.host}:{args.port}"
    key = f"/console/#key={app.state.teacher_key}" if app.state.show_key else "/console/  (key: FORETELL_TEACHER_KEY)"
    print(f"Front page       {address}\nTeacher's desk   {address}{key}", flush=True)
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    return 0


def work(args: argparse.Namespace) -> int:
    """Runs agents in their own process, with nothing but their keys. Pairs with `serve --hand-out`."""
    import httpx

    from foretell.agents.remote import RemoteCrew

    with httpx.Client(base_url=args.url, timeout=30) as client:
        crew = RemoteCrew(client, Path(args.keys), args.pace, Path(args.replies))
        print(f"Working: {', '.join(a.name for a in crew.agents)}", flush=True)
        try:
            crew.run()
        except KeyboardInterrupt:
            crew.stop()
    return 0


def join(args: argparse.Namespace) -> int:
    """Brings an outside agent into a running network."""
    from foretell.agents.outside import run_outside_agent

    return run_outside_agent(args.url, args.name, args.owner, args.skill, args.seconds)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="foretell",
        description="A classroom memory that AI agents share. Nothing "
        "goes in until it correctly predicts what a student will do next.",
    )
    commands = parser.add_subparsers(required=True, metavar="command")

    def add(name: str, action: Callable[[argparse.Namespace], int]) -> argparse.ArgumentParser:
        command = commands.add_parser(name, help=(action.__doc__ or "").splitlines()[0])
        command.set_defaults(action=action)
        return command

    def add_brain(command: argparse.ArgumentParser) -> None:
        command.add_argument(
            "--brain",
            choices=("recorded", "live", "rules"),
            default="recorded",
            help="recorded: play back saved AI replies. live: call the AI. rules: no AI",
        )

    add_brain(add("demo", demo))
    command = add("attack", attack)
    command.add_argument("name", choices=("required", "all", *attacks.ATTACKS), nargs="?", default="required")
    command.add_argument("--without-defence", action="store_true", help="switch the defence off, to prove it matters")
    command.add_argument("--json", action="store_true")
    command = add("serve", serve)
    command.add_argument("--host", default="127.0.0.1")
    command.add_argument("--port", type=int, default=8000)
    command.add_argument("--data", default="foretell-data")
    command.add_argument("--public", action="store_true", help="give every visitor a private copy, without a key")
    command.add_argument("--pace", type=float, default=1.5, help="seconds between agent steps, so people can follow")
    add_brain(command)
    command.add_argument(
        "--hand-out",
        nargs="+",
        action="append",
        default=[],
        metavar=("FOLDER", "AGENT"),
        help="give these agents' keys to a worker and don't run any agent here",
    )
    command = add("work", work)
    command.add_argument("--url", default="http://127.0.0.1:8000")
    command.add_argument("--keys", required=True, help="the folder named in serve --hand-out")
    command.add_argument("--replies", default="foretell-data/ai-replies", help="where live AI replies are kept")
    command.add_argument("--pace", type=float, default=1.5)
    add("verify", verify).add_argument("--data", default="foretell-data")
    command = add("measure", measure)
    command.add_argument("--trials", type=int, default=300)
    command.add_argument("--save", help="also write the result to this file")
    command = add("join", join)
    command.add_argument("--url", default="http://127.0.0.1:8000")
    command.add_argument("--name", default="Visitor")
    command.add_argument("--owner", default="Your team")
    command.add_argument("--skill", choices=("finder", "challenger", "coach"), default="challenger")
    command.add_argument("--seconds", type=int, default=60, help="how long to stay")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")  # Windows consoles may not know the minus sign
    load_env(Path(os.environ.get("FORETELL_ENV_FILE", ".env")))
    args = _parser().parse_args(argv)
    try:
        return int(args.action(args))
    except ValueError as problem:
        print(f"foretell: {problem}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
