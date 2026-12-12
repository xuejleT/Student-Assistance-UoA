#!/usr/bin/env python3
"""Maintain a student's private coaching queue across Codex conversations."""

import argparse
import os
import sqlite3
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from study_plan import TIMEZONE, build_plan, read_json, render_markdown


def positive(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return number


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, default=Path.home() / ".uoa-study" / "coach.sqlite3")
    commands = parser.add_subparsers(dest="command", required=True)
    add = commands.add_parser("add", help="Remember a personal learning goal")
    add.add_argument("goal")
    add.add_argument("--course", required=True)
    check = commands.add_parser("check-in", help="Resume goals and optionally prioritize current course evidence")
    check.add_argument("--evidence", type=Path)
    log = commands.add_parser("reflect", help="Record progress and a concrete next step or finish the goal")
    log.add_argument("id", type=positive)
    log.add_argument("--minutes", type=positive, required=True)
    log.add_argument("--learned", required=True)
    outcome = log.add_mutually_exclusive_group(required=True)
    outcome.add_argument("--next")
    outcome.add_argument("--done", action="store_true")
    commands.add_parser("history", help="Review past study sessions")
    args = parser.parse_args()
    for field in ("goal", "course", "learned", "next"):
        value = getattr(args, field, None)
        if value is not None and not value.strip():
            parser.error(f"{field} must contain text")
    try:
        plan = build_plan(read_json(args.evidence)) if getattr(args, "evidence", None) else None
        os.umask(0o077)
        args.state.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with sqlite3.connect(args.state) as db:
            db.execute("CREATE TABLE IF NOT EXISTS goals (id INTEGER PRIMARY KEY, course TEXT, goal TEXT, next_step TEXT, done INTEGER DEFAULT 0)")
            db.execute("CREATE TABLE IF NOT EXISTS sessions (id INTEGER PRIMARY KEY, goal_id INTEGER, studied_at TEXT, minutes INTEGER, learned TEXT)")
            if args.command == "add":
                row = db.execute("INSERT INTO goals(course,goal,next_step) VALUES(?,?,?)", (args.course, args.goal, args.goal))
                print(f"已记录目标 #{row.lastrowid} · {args.goal}")
            elif args.command == "reflect":
                row = db.execute("UPDATE goals SET next_step=?, done=? WHERE id=? AND done=0", (args.next, args.done, args.id))
                if not row.rowcount:
                    parser.error("找不到进行中的目标，请先 check-in")
                now = datetime.now(ZoneInfo(TIMEZONE)).isoformat(timespec="seconds")
                db.execute("INSERT INTO sessions(goal_id,studied_at,minutes,learned) VALUES(?,?,?,?)",
                           (args.id, now, args.minutes, args.learned))
                print("已完成个人目标" if args.done else f"下次从这里继续 · {args.next}")
            elif args.command == "history":
                print("学习记录")
                for at, course, goal, minutes, learned in db.execute(
                    "SELECT studied_at,course,goal,minutes,learned FROM sessions JOIN goals ON goals.id=goal_id ORDER BY sessions.id DESC"
                ):
                    print(f"{at} · {course} · {goal} · {minutes} 分钟 · {learned}")
            else:
                if plan:
                    print(f"课程安排 · {plan['start_date']} 至 {plan['end_date']}")
                    print(render_markdown(plan))
                goals = db.execute("SELECT id,course,goal,next_step FROM goals WHERE done=0 ORDER BY id").fetchall()
                print("个人目标" if goals else "还没有进行中的个人目标。你想学会什么？")
                for ident, course, goal, step in goals:
                    print(f"#{ident} · {course} · {goal}\n  下一步 · {step}")
    except (ValueError, OSError, sqlite3.Error, KeyError, OverflowError) as error:
        parser.exit(2, f"无法更新学习助理 · {error}\n")


if __name__ == "__main__":
    main()
