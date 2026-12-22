#!/usr/bin/env python3
"""
Генерирует анимированный SVG-график активности GitHub
и сохраняет его в output/activity.svg.
"""

import os
import sys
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
LEFT_PAD = 35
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


def build_svg(calendar: dict) -> str:
    weeks = calendar["weeks"]
    total = calendar["totalContributions"]

    num_weeks = len(weeks)
    width = LEFT_PAD + num_weeks * (CELL + GAP) + GAP
    height = TOP_PAD + 7 * (CELL + GAP) + BOTTOM_PAD

    parts = []
    parts.append(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">'
    )
    parts.append(
        """
        <style>
          text {
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif;
          }
          .cell {
            transform-box: fill-box;
            transform-origin: center;
            animation: fadeIn 0.55s cubic-bezier(0.22, 1, 0.36, 1) both;
          }
          .pulse {
            animation: pulseWave 2.6s ease-in-out infinite;
          }
          .title-anim {
            animation: fadeIn 0.7s ease-out both;
          }
          @keyframes fadeIn {
            0% { opacity: 0; transform: translateY(4px) scale(0.75); }
            100% { opacity: 1; transform: translateY(0) scale(1); }
          }
          @keyframes pulseWave {
            0%, 100% { opacity: 0.86; filter: brightness(1); }
            50% { opacity: 1; filter: brightness(1.18); }
          }
          @media (prefers-reduced-motion: reduce) {
            .cell, .pulse, .title-anim { animation: none !important; }
          }
        </style>
        """
    )

    # Фон-карточка
    parts.append(
        f'<rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="10" '
        f'fill="#ffffff" stroke="#d0d7de"/>'
    )

    # Заголовок
    parts.append(
        f'<text class="title-anim" x="{LEFT_PAD}" y="26" font-size="14" '
        f'font-weight="600" fill="#24292f">'
        f'Вкладов за последний год: {total}'
        f'</text>'
    )

    for w_idx, week in enumerate(weeks):
        x = LEFT_PAD + w_idx * (CELL + GAP)
        for day in week["contributionDays"]:
            weekday = datetime.strptime(day["date"], "%Y-%m-%d").weekday()
            row = (weekday + 1) % 7  # вс — верхняя строка, сб — нижняя
            y = TOP_PAD + row * (CELL + GAP)

            count = day["contributionCount"]
            level = level_to_int(day["contributionLevel"])
            color = LEVEL_COLORS[level]

            fade_delay = min(1.2, w_idx * 0.018 + row * 0.014)

            if count > 0:
                # Волна идёт по диагонали; задержка зациклена в пределах периода
                pulse_delay = ((w_idx * 0.06 + row * 0.09) % 2.6)
                parts.append(
                    f'<g class="cell" style="animation-delay:{fade_delay:.2f}s">'
                    f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="2" '
                    f'fill="{color}" class="pulse" style="animation-delay:{pulse_delay:.2f}s">'
                    f'<title>{day["date"]}: {count}</title>'
                    f'</rect></g>'
                )
            else:
                parts.append(
                    f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="2" '
                    f'fill="{color}" class="cell" style="animation-delay:{fade_delay:.2f}s">'
                    f'<title>{day["date"]}: {count}</title>'
                    f'</rect>'
                )

    parts.append("</svg>")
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
