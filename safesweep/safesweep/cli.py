"""Command line interface."""

import argparse
import json
import os
import sys

from rich.console import Console
from rich.markup import escape
from rich.table import Table

from .agent import PEAS, RecoveryAgent
from .fsutil import human_size
from .knowledge import KINDS
from .planner import greedy
from .safety import SafetyError
from .utility import PROFILES, settings_for

console = Console()
COLORS = {"ELIGIBLE": "green", "REVIEW": "yellow", "BLOCKED": "red"}


def show_scan(scan):
    table = Table(title=f"Scan of {escape(scan.workspace)}")
    for name in ("ID", "Item", "Kind", "Size", "Status", "Belief"):
        table.add_column(name, justify="right" if name in ("Size", "Belief") else "left")
    for c in scan.candidates:
        color = COLORS[c.status]
        table.add_row(c.id, escape(c.path), KINDS[c.kind].label, human_size(c.size),
                      f"[{color}]{c.status}[/{color}]", f"{c.confidence:.1%}")
    console.print(table)
    console.print(f"{scan.total_files} files, {human_size(scan.total_bytes)}, {scan.seconds:.2f} s")
    for path, reason in scan.skipped:
        console.print(f"skipped {escape(path)}: {reason}", style="dim")


def show_plan(plan):
    table = Table(title=f"Plan {plan.id} ({plan.profile})")
    for name in ("", "ID", "Item", "Size", "Status", "Belief", "Utility", "Reason"):
        table.add_column(name, justify="right" if name in ("Size", "Belief", "Utility") else "left")
    for c in sorted(plan.items, key=lambda c: (c.id not in plan.chosen, -c.utility)):
        picked = c.id in plan.chosen
        table.add_row("[green]MOVE[/green]" if picked else "keep", c.id, escape(c.path), human_size(c.size),
                      f"[{COLORS[c.status]}]{c.status}[/]", f"{c.confidence:.0%}", f"{c.utility:.1f}",
                      c.recipe if picked else plan.reasons[c.id])
    console.print(table)
    console.print(f"Selected {len(plan.chosen)} items, {human_size(plan.freed)}, "
                  f"rebuild time about {plan.minutes:.0f} min, utility {plan.utility:.1f}")
    proof = "best possible plan" if plan.optimal else "best plan found before the search limit"
    console.print(f"Search: {plan.nodes} nodes, {plan.pruned} pruned, {proof}")
    if plan.target_bytes and not plan.target_met:
        console.print(f"Target {human_size(plan.target_bytes)} cannot be reached safely with this profile.", style="yellow")


def show_item(plan, key):
    c = next((i for i in plan.items if key in (i.id, i.path)), None)
    if not c:
        raise SafetyError(f"item not found in plan: {key}")
    console.print(f"[bold]{escape(c.path)}[/bold] ({KINDS[c.kind].label}, {human_size(c.size)})")
    console.print(f"Status {c.status}. Decision: {plan.reasons[c.id]}. Recovery: {c.recipe or 'none known'}")
    console.print("\nRules fired")
    for rule, needs, adds, why in c.trace:
        console.print(f"  {rule}: {needs} => {adds} ({why})")
    console.print("\nBelief update, starting at 50%")
    for name, seen, ratio, after in c.belief_steps:
        console.print(f"  {name}={seen}: odds x{ratio} -> {after:.1%}")
    console.print(f"\nUtility {c.utility:.2f} = space {c.space_value:.2f} - risk {c.risk_cost:.2f} "
                  f"- rebuild {c.rebuild_cost:.2f}")


def show_results(results):
    for r in results:
        color = "red" if r.status in ("BLOCKED", "FAILED") else "green"
        console.print(f"[{color}]{r.status:<12}[/{color}] {r.action_id:<13} {escape(r.path)}: {escape(r.detail)}")


def interactive(agent, args):
    keep = set()
    while True:
        plan = agent.propose(args.profile, args.target, keep, args.minutes)
        show_plan(plan)
        if not plan.chosen:
            return
        answer = console.input("\n\\[a]pprove, \\[k]eep <id ...>, \\[e]xplain <id>, \\[q]uit: ").strip().split()
        command = answer[0].lower() if answer else ""
        if command == "q":
            return
        if command == "k":
            unknown = [i for i in answer[1:] if not plan.item(i)]
            if unknown:
                console.print(f"unknown id: {', '.join(unknown)}", style="red")
            keep |= set(answer[1:]) - set(unknown)
        elif command == "e" and len(answer) > 1:
            show_item(plan, answer[1])
            console.input("\nPress Enter to continue ")
        elif command == "a":
            agent.approve(plan.id)
            show_results(agent.execute(plan.id, dry_run=False))
            console.print("Undo with: restore --all. Disk space is freed only after: purge")
            return


def build_parser():
    parser = argparse.ArgumentParser(prog="safesweep", description="Safe local workspace recovery agent")
    parser.add_argument("-w", "--workspace", default=os.environ.get("SAFESWEEP_WORKSPACE"),
                        help="folder to work on (or set SAFESWEEP_WORKSPACE)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("scan", help="list artifacts and their status")
    for name in ("plan", "run"):
        p = sub.add_parser(name, help="propose a plan" if name == "plan" else "plan, approve and execute interactively")
        p.add_argument("--profile", choices=PROFILES, default="balanced")
        p.add_argument("--target", type=float, default=0, help="space to recover in MB")
        p.add_argument("--minutes", type=float, help="change the rebuild time limit")
        if name == "plan":
            p.add_argument("--keep", nargs="*", default=[], help="item ids to leave alone")
            p.add_argument("--json", action="store_true")
    p = sub.add_parser("compare", help="compare the three profiles and the greedy planner")
    p.add_argument("--minutes", type=float, help="change the rebuild time limit")
    p = sub.add_parser("explain", help="show why an item got its decision")
    p.add_argument("item", help="item id or path")
    p.add_argument("--plan")
    p = sub.add_parser("approve", help="approve a plan")
    p.add_argument("plan")
    p.add_argument("--only", nargs="*", help="approve only these item ids")
    p = sub.add_parser("execute", help="dry run by default; --apply moves files")
    p.add_argument("plan")
    p.add_argument("--apply", action="store_true")
    sub.add_parser("quarantine", help="list quarantined items")
    p = sub.add_parser("restore", help="put items back")
    p.add_argument("ids", nargs="*")
    p.add_argument("--all", action="store_true")
    p = sub.add_parser("purge", help="permanently delete quarantined items")
    p.add_argument("--confirm", default="", help="type PURGE")
    p.add_argument("--older-than", type=int, default=0, metavar="DAYS")
    sub.add_parser("history", help="show the event log")
    sub.add_parser("peas", help="show the agent description")
    return parser


def dispatch(args):
    if args.command == "peas":
        for name, text in PEAS.items():
            console.print(f"[bold]{name}[/bold]: {text}")
        return
    if not args.workspace:
        raise SafetyError("choose a folder with -w or SAFESWEEP_WORKSPACE")
    agent = RecoveryAgent(args.workspace)
    if args.command == "scan":
        show_scan(agent.scan())
    elif args.command == "plan":
        plan = agent.propose(args.profile, args.target, args.keep, args.minutes)
        print(json.dumps(plan.to_dict(), indent=2)) if args.json else show_plan(plan)
    elif args.command == "run":
        interactive(agent, args)
    elif args.command == "compare":
        table = Table(title="Recovery options")
        for name in ("Profile", "Items", "Space", "Rebuild min", "Utility", "Greedy utility"):
            table.add_column(name)
        for name in PROFILES:
            profile = settings_for(name, args.minutes)
            plan = agent.propose(name, max_minutes=args.minutes, save=False)
            simple = greedy(plan.items, profile, plan.dup_groups)
            table.add_row(name, str(len(plan.chosen)), human_size(plan.freed), f"{plan.minutes:.0f}",
                          f"{plan.utility:.1f}", f"{simple.utility:.1f}")
        console.print(table)
    elif args.command == "explain":
        plan_id = args.plan or agent.store.latest_plan_id()
        plan = agent.store.load_plan(plan_id) if plan_id else None
        if not plan:
            raise SafetyError("make a plan first")
        show_item(plan, args.item)
    elif args.command == "approve":
        ids = agent.approve(args.plan, args.only)
        console.print(f"Approved {len(ids)} items. Next: execute {args.plan} (add --apply to move files)")
    elif args.command == "execute":
        show_results(agent.execute(args.plan, dry_run=not args.apply))
    elif args.command == "quarantine":
        rows = agent.quarantined()
        for row in rows:
            console.print(f"{row['id']}  {human_size(row['size']):>9}  {escape(row['path'])}  ({row['created']})")
        console.print(f"{len(rows)} items in quarantine")
    elif args.command == "restore":
        if args.all:
            show_results(agent.restore_all())
        elif args.ids:
            show_results([agent.restore(i) for i in args.ids])
        else:
            raise SafetyError("give action ids or --all")
    elif args.command == "purge":
        freed, results = agent.purge(args.confirm, args.older_than)
        show_results(results)
        console.print(f"Freed {human_size(freed)}")
    elif args.command == "history":
        for e in reversed(agent.store.events()):
            console.print(f"{e['time']}  {e['event']:<12} {escape(e['detail'])}")


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        dispatch(build_parser().parse_args(argv))
    except (SafetyError, ValueError) as error:
        console.print(f"Refused: {escape(str(error))}", style="red")
        return 1
    except (KeyboardInterrupt, EOFError):
        console.print("\nStopped. Nothing else was changed.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
