#!/usr/bin/env python3
"""
Генерирует анимированный SVG-график активности GitHub
и сохраняет его в output/activity.svg.
"""

import os
import sys
import math
from datetime import datetime

import requests

GH_TOKEN = os.environ.get("GH_TOKEN")
GH_ACTOR = os.environ.get("GH_ACTOR") or os.environ.get("GITHUB_ACTOR")

if not GH_TOKEN:
    sys.exit("❌ Не задана переменная окружения GH_TOKEN")
if not GH_ACTOR:
    sys.exit("❌ Не задана переменная окружения GH_ACTOR или GITHUB_ACTOR")

API_URL = "https://api.github.com/graphql"

LEVEL_COLORS = {
    0: "#ebedf0",
    1: "#9be9a8",
    2: "#40c463",
    3: "#30a14e",
    4: "#216e39",
}

CELL = 11
GAP = 3
LEFT_PAD = 20
TOP_PAD = 44
BOTTOM_PAD = 26

QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
            contributionLevel
          }
        }
      }
    }
  }
}
"""


def fetch_calendar():
    headers = {
        "Authorization": f"bearer {GH_TOKEN}",
        "Content-Type": "application/json",
    }
    payload = {"query": QUERY, "variables": {"login": GH_ACTOR}}

    resp = requests.post(API_URL, headers=headers, json=payload, timeout=30)
    if resp.status_code != 200:
        sys.exit(f"❌ GitHub API вернул {resp.status_code}: {resp.text[:500]}")

    data = resp.json()
    if "errors" in data:
        sys.exit(f"❌ Ошибка GraphQL: {data['errors']}")

    calendar = (
        data.get("data", {})
        .get("user", {})
        .get("contributionsCollection", {})
        .get("contributionCalendar")
    )
    if not calendar:
        sys.exit("❌ Не удалось получить contributionCalendar")

    return calendar


def level_to_int(level: str) -> int:
    return {
        "NONE": 0,
        "FIRST_QUARTILE": 1,
        "SECOND_QUARTILE": 2,
        "THIRD_QUARTILE": 3,
        "FOURTH_QUARTILE": 4,
    }.get(level, 0)


SNAKE = ("#fff2c3", "#ffd06b", "#ffb03d", "#f0902b",
         "#df762c", "#b85328", "#8d3923", "#682929")


def snake_route(columns, width):
    """Двигаемся вправо, в каждой неделе обходим активные дни от ближнего края."""
    step = CELL + GAP
    row = 3
    points = [(-20, TOP_PAD + row * step + CELL / 2)]
    distance = 0

    def move(x, y):
        nonlocal distance
        last_x, last_y = points[-1]
        distance += abs(x - last_x) + abs(y - last_y)
        points.append((x, y))

    for col, days in enumerate(columns):
        x = LEFT_PAD + col * step + CELL / 2
        move(x, points[-1][1])
        targets = sorted(r for r, day in days.items() if day["contributionCount"])
        if not targets:
            # На пустом участке змейка меняет высоту раз в семь недель.
            if col % 7 == 4:
                targets = [(1, 4, 2, 5)[(col // 7) % 4]]
        elif abs(row - targets[-1]) < abs(row - targets[0]):
            targets.reverse()
        for target in targets:
            if target != row:
                row = target
                move(x, TOP_PAD + row * step + CELL / 2)

    move(width + 8 * step, points[-1][1])
    path = "M" + " L".join(f"{x:g},{y:g}" for x, y in points)
    return path, distance, points


def contact_intervals(points, x, y, period, seconds):
    """Интервалы пересечения клетки с любой частью змейки."""
    intervals = []
    step = CELL + GAP
    for index in range(len(SNAKE)):
        radius = 6.5 - index * .45
        lag = index * step * .86 * seconds
        distance = 0.0
        for (ax, ay), (bx, by) in zip(points, points[1:]):
            length = abs(bx - ax) + abs(by - ay)
            if not length:
                continue
            if ay == by:
                off = max(y - ay, ay - (y + CELL), 0)
                start, end = ax, bx
                lo, hi = x, x + CELL
            else:
                off = max(x - ax, ax - (x + CELL), 0)
                start, end = ay, by
                lo, hi = y, y + CELL
            if off <= radius:
                reach = math.sqrt(radius * radius - off * off)
                a, b = max(min(start, end), lo - reach), min(max(start, end), hi + reach)
                if a < b:
                    enter, leave = sorted((abs(a - start), abs(b - start)))
                    t0 = (distance + enter) * seconds + lag
                    t1 = (distance + leave) * seconds + lag
                    # Путь заканчивается за экраном, поэтому касания не переходят в новый цикл.
                    intervals.append((max(0.0, t0), min(period, t1)))
            distance += length
    merged = []
    for a, b in sorted(intervals):
        if b <= a:
            continue
        if merged and a <= merged[-1][1] + 1e-8:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    return merged


def dim_animation(intervals, period):
    # Один и тот же SVG-таймер для траектории и клеток, без CSS-задержек.
    times = [0.0]
    values = ["1"]
    for a, b in intervals:
        times.extend((a / period, b / period))
        values.extend((".12", "1"))
    times.append(1.0)
    values.append("1")
    key_times = ";".join(f"{t:.8f}" for t in times)
    return (f'<animate attributeName="opacity" begin="0s" dur="{period:.5f}s" '
            f'calcMode="discrete" keyTimes="{key_times}" values="{";".join(values)}" '
            'repeatCount="indefinite"/>')


def build_svg(calendar: dict) -> str:
    columns = [
        {datetime.fromisoformat(d["date"]).isoweekday() % 7: d
         for d in week["contributionDays"]}
        for week in calendar["weeks"]
    ]
    total = calendar["totalContributions"]
    step = CELL + GAP
    width = 2 * LEFT_PAD + len(columns) * step - GAP
    height = TOP_PAD + 7 * step + BOTTOM_PAD
    path, distance, points = snake_route(columns, width)
    # animateMotion движется с постоянной скоростью по всей длине пути.
    period = round(max(16, distance / 95), 5)
    seconds = period / distance
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" overflow="hidden">',
        f'<title>Вкладов за последний год: {total}</title>',
        """<style>
          text { font-family: -apple-system, "Segoe UI", Arial, sans-serif }
          @media (prefers-color-scheme: dark) {
            .card { fill: #12131c; stroke: #242330 }
            text { fill: #f3e8d0 }
            .l0 { fill: #242330 }
            .l1 { fill: #915635 }
            .l2 { fill: #c68335 }
            .l3 { fill: #eda950 }
            .l4 { fill: #ffdb83 }
          }
          @media (prefers-reduced-motion: reduce) {
            .eat { opacity: 1 !important }
            .snake { display: none }
          }
        </style>""",
        f'<rect class="card" x=".5" y=".5" width="{width-1}" height="{height-1}" '
        'rx="10" fill="#ffffff" stroke="#d0d7de"/>',
        f'<text x="{LEFT_PAD}" y="26" font-size="14" font-weight="600" '
        f'fill="#24292f">Вкладов за последний год: {total}</text>',
    ]
    for col, days in enumerate(columns):
        x = LEFT_PAD + col * step
        for row, day in days.items():
            y = TOP_PAD + row * step
            count = day["contributionCount"]
            level = level_to_int(day["contributionLevel"])
            attrs = f'class="l{level}"'
            animation = ""
            if count:
                contacts = contact_intervals(points, x, y, period, seconds)
                if contacts:
                    attrs = f'class="l{level} eat"'
                    animation = dim_animation(contacts, period)
            parts.append(
                f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="2" '
                f'fill="{LEVEL_COLORS[level]}" {attrs}>'
                f'<title>{day["date"]}: {count}</title>{animation}</rect>'
            )

    parts.append('<g class="snake" pointer-events="none">')
    for index in reversed(range(len(SNAKE))):
        # Отрицательный старт размещает хвост за пределами графика до входа.
        begin = 0 if index == 0 else index * step * .86 * seconds - period
        parts.append(
            f'<circle r="{6.5 - index * .45:.2f}" fill="{SNAKE[index]}">'
            f'<animateMotion path="{path}" dur="{period:.5f}s" begin="{begin:.8f}s" '
            'calcMode="paced" repeatCount="indefinite"/></circle>'
        )
    parts.append("</g></svg>")
    return "\n".join(parts)


def main():
    calendar = fetch_calendar()
    svg = build_svg(calendar)

    out_dir = "output"
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, "activity.svg")

    with open(out_path, "w", encoding="utf-8") as f:
        f.write(svg)

    print(f"✅ SVG сохранён: {out_path} ({calendar['totalContributions']} contributions)")


if __name__ == "__main__":
    main()
