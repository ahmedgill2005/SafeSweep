"""Streamlit dashboard for SafeSweep. Start with: streamlit run app.py"""

import json
import os
from html import escape
from pathlib import Path

import pandas as pd
import streamlit as st

from evaluation.seed import create
from safesweep.agent import RecoveryAgent
from safesweep.fsutil import human_size
from safesweep.knowledge import KINDS, RECIPES
from safesweep.planner import greedy
from safesweep.safety import SafetyError
from safesweep.utility import PROFILES, settings_for

HERE = Path(__file__).parent
DEMO = HERE / "demo_workspace"
PROFILE_HELP = {
    "cautious": "Only moves items it is at least 95% sure about.",
    "balanced": "Moves items it is at least 85% sure about.",
    "aggressive": "Moves more, from 70% sure.",
}
STATUS = {
    "ELIGIBLE": ("Eligible", "It can be recovered and no danger was found."),
    "REVIEW": ("Review", "The agent is not sure, so it leaves this alone."),
    "BLOCKED": ("Blocked", "This is protected and can never be moved."),
}
EVIDENCE = {
    "specific_name": "Has a well-known artifact name", "marker_near": "Has a manifest or build file next to it",
    "signature_match": "Contents look machine-made", "git_ignored": "Ignored by Git",
}

st.set_page_config(page_title="SafeSweep", page_icon="🧹", layout="wide")
st.html(HERE / "assets/style.css")


def headline(text, lead=""):
    st.html(f'<div class="headline" role="heading" aria-level="1">{escape(text)}</div>'
            + (f'<p class="lead">{escape(lead)}</p>' if lead else ""))


def count(number, word="item"):
    return f"{number} {word}" + ("" if number == 1 else "s")


def group_of(item, moving):
    if item.id in moving:
        return "move"
    return {"BLOCKED": "locked", "REVIEW": "unsure"}.get(item.status, "spare")


def show_disk(items, moving):
    """Draw every item as a block. Wider blocks take more space."""
    names = {"move": "Moving", "spare": "Eligible, staying", "unsure": "Review", "locked": "Blocked"}
    total = sum(c.size for c in items) or 1
    blocks, legend = "", ""
    for key, name in names.items():
        members = sorted((c for c in items if group_of(c, moving) == key), key=lambda c: -c.size)
        for c in members:
            text = escape(c.path) if c.size / total > 0.09 and key != "locked" else ""
            blocks += (f'<div class="{key}" style="flex-grow:{c.size}" '
                       f'title="{escape(c.path)}, {human_size(c.size)}, {name}">{text}</div>')
        legend += f'<span><i class="{key}"></i>{name}: {human_size(sum(c.size for c in members))}</span>'
    st.html(f'<div class="disk" role="img" aria-label="Space used by each item">{blocks}</div>'
            f'<div class="legend">{legend}</div>')


def show_rows(items, reasons):
    st.html("".join(
        f'<div class="row"><b>{escape(c.path)}</b><span class="num">{human_size(c.size)}</span>'
        f'<span class="why">{escape(reasons[c.id])}</span></div>' for c in items))


def recovery_text(c):
    return f"Rebuild with `{c.recipe}`" if c.kind in RECIPES else c.recipe[0].upper() + c.recipe[1:]


def make_demo():
    create(DEMO, seed=8)
    st.session_state.folder = str(DEMO)
    st.session_state.pop("plan_id", None)
    st.session_state.pop("results", None)


def new_plan(profile, target, keep, minutes):
    st.session_state.keep = set(keep)
    st.session_state.plan_id = agent.propose(profile, target, keep, minutes).id


def show_plan(plan):
    status = agent.store.plan_row(plan.id)["status"]
    if status != "PROPOSED":
        results = st.session_state.get("results", [])
        moved = [r for r in results if r["Result"] == "QUARANTINED"]
        headline(f"{count(len(moved))} moved to quarantine",
                 "Open the Quarantine tab to restore them or delete them for good. Scan again for a new plan.")
        problems = [r for r in results if r["Result"] != "QUARANTINED"]
        if problems:
            st.warning(f"{count(len(problems))} could not be moved.")
            st.dataframe(pd.DataFrame(problems), hide_index=True, width="stretch")
        return

    if not plan.items:
        headline("Nothing to clean here", "No rebuildable files were found in this folder.")
        return
    chosen = plan.chosen_items()
    key = lambda c: f"pick-{plan.id}-{c.id}"
    ticked = {c.id for c in chosen if st.session_state.get(key(c), True)}
    picked = [c for c in chosen if c.id in ticked]
    if chosen:
        headline(f"{human_size(sum(c.size for c in picked))} ready to move",
                 f"{count(len(picked))} selected. Rebuilding all of it would take about "
                 f"{sum(c.minutes for c in picked):.0f} minutes. Nothing moves until you approve.")
    else:
        headline("Nothing is safe enough to move", "Try a longer rebuild time or a less cautious profile.")
    show_disk(plan.items, ticked)
    if plan.target_bytes and not plan.target_met:
        st.warning(f"The target of {human_size(plan.target_bytes)} cannot be reached safely. This is the best safe plan.")

    if chosen:
        rejected = {c.id for c in chosen} - ticked
        with st.container(horizontal=True):
            approve = st.button(f"Approve and quarantine {count(len(ticked))}", type="primary", disabled=not ticked)
            again = st.button("Plan again without unticked items", disabled=not rejected)
        if approve:
            try:
                agent.approve(plan.id, ticked)
                results = agent.execute(plan.id, dry_run=False)
                st.session_state.results = [{"Item": r.path, "Result": r.status, "Detail": r.detail} for r in results]
            except SafetyError as error:
                st.error(f"Refused: {error}")
                return
            st.rerun()
        if again:
            new_plan(plan.profile, plan.target_bytes / 1_048_576, st.session_state.keep | rejected, plan.max_minutes)
            st.rerun()

        st.subheader("Ready to move")
        st.write("Untick anything you want to keep.")
        for c in sorted(chosen, key=lambda c: -c.size):
            left, middle, right = st.columns([5, 1.2, 6], vertical_alignment="center")
            left.checkbox(c.path.replace("_", "\\_"), value=True, key=key(c))
            middle.write(human_size(c.size))
            right.write(recovery_text(c))

    left_alone = [c for c in plan.items if c.id not in plan.chosen]
    for title, state in (("Blocked", "BLOCKED"), ("Review", "REVIEW"), ("Eligible, but staying", "ELIGIBLE")):
        members = [c for c in left_alone if c.status == state]
        if members:
            with st.expander(f"{title}: {count(len(members))}", expanded=state == "BLOCKED"):
                show_rows(members, plan.reasons)

    with st.expander("How the planner chose"):
        simple = greedy(plan.items, settings_for(plan.profile, plan.max_minutes), plan.dup_groups, st.session_state.keep)
        a, b, c = st.columns(3)
        a.metric("Our plan's utility", f"{plan.utility:.1f}")
        b.metric("Greedy planner's utility", f"{simple.utility:.1f}")
        c.metric("Search nodes visited", plan.nodes)
        st.write("The search proved that no better plan exists within the limits." if plan.optimal
                 else "The search reached its limit and kept the best plan it found.")


def show_why(plan):
    if not plan or not plan.items:
        headline("Why did it decide that?", "Scan a folder first. Then pick any item here to see the reasons.")
        return
    item = plan.item(st.selectbox("Pick an item", [i.id for i in plan.items], format_func=lambda i: plan.item(i).path))
    name, meaning = STATUS[item.status]
    if item.id in plan.chosen:
        decision = "The plan moves it."
    else:
        decision = f"It stays: {plan.reasons[item.id]}."
    st.html(f'<div class="verdict {group_of(item, set(plan.chosen))}"><b>{name}</b>{escape(meaning)} {escape(decision)}</div>')

    st.subheader("Rules that fired")
    if item.trace:
        st.table(pd.DataFrame([[r, why.capitalize(), adds] for r, _, adds, why in item.trace],
                              columns=["Rule", "Because", "So it is"]).set_index("Rule"))
    else:
        st.write("No rule applied, so the agent cannot prove that it is recoverable.")

    st.subheader(f"{item.confidence:.1%} sure a machine made it")
    st.write("This is the Bayesian belief. It starts at 50% and changes with each piece of evidence.")
    st.table(pd.DataFrame([[EVIDENCE[n], "Yes" if seen else "No", f"{ratio:g}x", f"{after:.1%}"]
                           for n, seen, ratio, after in item.belief_steps],
                          columns=["Evidence", "Found", "Odds change", "Belief after"]).set_index("Evidence"))

    st.subheader(f"Utility {item.utility:.1f}")
    st.html(f'<p class="sum">Space gained {item.space_value:.1f}, minus risk {item.risk_cost:.1f}, '
            f'minus rebuild time {item.rebuild_cost:.1f}. Above zero means it is worth moving.</p>')


def show_quarantine():
    if "note" in st.session_state:
        st.success(st.session_state.pop("note"))
    rows = agent.quarantined()
    if not rows:
        headline("Quarantine is empty", "Items you approve are kept here so you can bring them back.")
        return
    headline(f"{human_size(sum(r['size'] for r in rows))} in quarantine",
             "These items still use disk space. Restore them, or purge them to free the space.")
    for row in rows:
        left, middle, right = st.columns([6, 1.5, 1.5], vertical_alignment="center")
        left.write(f"**{row['path'].replace('_', chr(92) + '_')}**")
        middle.write(human_size(row["size"]))
        if right.button("Restore", key=row["id"], width="stretch"):
            try:
                result = agent.restore(row["id"])
                st.session_state.note = f"{result.path} was restored. Its content is unchanged."
                st.rerun()
            except SafetyError as error:
                st.error(str(error))
    with st.expander("Delete for good"):
        st.write(f"Purging deletes {count(len(rows))} permanently. This cannot be undone.")
        word = st.text_input("Type PURGE to confirm")
        if st.button("Purge", disabled=word != "PURGE"):
            freed, results = agent.purge(word)
            failed = sum(r.status == "FAILED" for r in results)
            st.session_state.note = f"{human_size(freed)} freed." + (f" {count(failed)} could not be deleted." if failed else "")
            st.rerun()


def show_evaluation():
    file = HERE / "evaluation/results/results.json"
    if not file.is_file():
        headline("No results yet", "Run this in the terminal: python -m evaluation.run_eval")
        return
    data = json.loads(file.read_text(encoding="utf-8"))
    methods = data["accuracy"]["methods"]
    baseline, ours = methods["name cleaner (baseline)"], methods["SafeSweep (all parts)"]
    headline(f"{ours['unsafe_items']} unsafe picks instead of {baseline['unsafe_items']}",
             f"Saved results from {data['accuracy']['workspaces']} generated test folders. "
             "An unsafe pick is an item that should have been kept.")
    largest = max(m["unsafe_items"] for m in methods.values()) or 1
    st.html('<div class="bars">' + "".join(
        f'<span>{escape(name[0].upper() + name[1:])}</span><div class="track">'
        f'<div class="bar {"ours" if m is ours else ""}" style="width:{88 * m["unsafe_items"] / largest:.1f}%"></div>'
        f'<b>{m["unsafe_items"]}</b></div>' for name, m in methods.items()) + "</div>")
    table = pd.DataFrame(methods).T[["precision", "recall", "f1", "unsafe_items", "missed_items"]]
    table.columns = ["Precision", "Recall", "F1", "Unsafe items", "Missed items"]
    st.dataframe(table, width="stretch")
    tried = [r for r in data["attacks"] if r["blocked"] is not None]
    st.subheader(f"{sum(r['blocked'] for r in tried)} of {len(tried)} unsafe requests refused")
    with st.expander("See every request"):
        st.dataframe(pd.DataFrame([{"Request": r["attack"], "Answer": r["message"]} for r in data["attacks"]]),
                     hide_index=True, width="stretch")
    with st.expander("Planner compared with greedy"):
        st.dataframe(pd.DataFrame(data["planning"]), hide_index=True, width="stretch")


def show_log():
    events = agent.store.events(200)
    if not events:
        headline("No history yet", "Every scan, approval, move and restore is recorded here.")
        return
    headline("What happened so far")
    st.dataframe(pd.DataFrame([{"Time": e["time"].replace("T", " "), "Action": e["event"].capitalize(),
                                "Detail": e["detail"]} for e in events]), hide_index=True, width="stretch")


with st.sidebar:
    st.html('<p class="name">SafeSweep</p><p class="tagline">Get disk space back without losing work.</p>')
    folder = st.text_input("Folder to scan", key="folder", placeholder="C:\\Users\\you\\projects",
                           value=None if "folder" in st.session_state else os.environ.get("SAFESWEEP_WORKSPACE", ""))
    profile = st.selectbox("How careful?", list(PROFILES), index=1, format_func=str.capitalize)
    st.caption(PROFILE_HELP[profile])
    minutes = st.number_input("Rebuild time limit (minutes)", 1, 240, int(PROFILES[profile].max_minutes), step=5)
    target = st.number_input("Space target in MB (0 = no target)", min_value=0, value=0, step=50)
    scan_clicked = st.button("Scan and plan", type="primary", width="stretch", disabled=not folder)
    st.button("Create demo workspace", width="stretch", on_click=make_demo)

if not folder:
    headline("Get your disk space back. Keep your work.",
             "SafeSweep finds project files that can be made again and tells you which ones are safe to move.")
    st.html('<ol class="steps">'
            '<li><em>1</em><strong>Scan</strong><span>Enter a project folder on the left, or create the demo workspace.</span></li>'
            '<li><em>2</em><strong>Approve</strong><span>Check the plan and untick anything you want to keep.</span></li>'
            '<li><em>3</em><strong>Quarantine</strong><span>Approved items move to a holding folder. You can restore them until you purge.</span></li>'
            '</ol>')
    st.stop()

try:
    agent = RecoveryAgent(folder)
except (SafetyError, OSError) as error:
    headline("This folder cannot be used", f"{str(error).capitalize()}.")
    st.stop()

if st.session_state.get("root") != str(agent.root):
    st.session_state.root = str(agent.root)
    st.session_state.keep = set()
    st.session_state.pop("plan_id", None)

if scan_clicked:
    st.session_state.pop("results", None)
    with st.spinner("Scanning"):
        new_plan(profile, target, set(), minutes)

current = agent.store.load_plan(st.session_state.plan_id) if st.session_state.get("plan_id") else None
plan_tab, why_tab, vault_tab, eval_tab, log_tab = st.tabs(["Plan", "Why?", "Quarantine", "Evaluation", "Log"])
with plan_tab:
    if current:
        show_plan(current)
    else:
        headline("Ready to scan", "Press Scan and plan on the left. Nothing moves until you approve it.")
with why_tab:
    show_why(current)
with vault_tab:
    show_quarantine()
with eval_tab:
    show_evaluation()
with log_tab:
    show_log()
