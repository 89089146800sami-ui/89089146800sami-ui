#!/usr/bin/env python3
"""
Генерирует SVG-график активности GitHub (contribution calendar)
и сохраняет его в output/activity.svg.
Зависимости: requests
"""

import json
import os
import sys
from datetime import datetime, timezone, timedelta

import requests

# ---------------------------------------------------------------------------
# Настройки
# ---------------------------------------------------------------------------

GH_TOKEN = os.environ.get("GH_TOKEN")
GH_ACTOR = os.environ.get("GH_ACTOR") or os.environ.get("GITHUB_ACTOR")

if not GH_TOKEN:
    sys.exit("❌ Не задана переменная окружения GH_TOKEN")

if not GH_ACTOR:
    sys.exit("❌ Не задана переменная окружения GH_ACTOR или GITHUB_ACTOR")

API_URL = "https://api.github.com/graphql"

# Цвета для уровней вклада (0–4). Можно заменить на свою палитру.
LEVEL_COLORS = {
    0: "#ebedf0",   # нет вкладов
    1: "#9be9a8",   # мало
    2: "#40c463",   # средне
    3: "#30a14e",   # много
    4: "#216e39",   # очень много
}

# Размеры одного квадрата и отступов
CELL = 11
GAP = 3
LEFT_PAD = 35
TOP_PAD = 40
BOTTOM_PAD = 25

# ---------------------------------------------------------------------------
# GraphQL-запрос
# ---------------------------------------------------------------------------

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
    """Возвращает contributionCalendar из GitHub GraphQL API."""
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
        sys.exit("❌ Не удалось получить contributionCalendar из ответа API")

    return calendar


# ---------------------------------------------------------------------------
# Генерация SVG
# ---------------------------------------------------------------------------

def level_to_int(level: str) -> int:
    """Преобразует строковый уровень GitHub в число 0–4."""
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
        '<style>'
        'text { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; }'
        '</style>'
    )

    # Фон
    parts.append(f'<rect width="{width}" height="{height}" fill="#ffffff"/>')

    # Заголовок с общим числом вкладов
    parts.append(
        f'<text x="{LEFT_PAD}" y="24" font-size="14" font-weight="600" fill="#24292f">'
        f'{total} contributions in the last year'
        f'</text>'
    )

    # Сетка
    for w_idx, week in enumerate(weeks):
        x = LEFT_PAD + w_idx * (CELL + GAP)
        for day in week["contributionDays"]:
            # weekday: 0 — воскресенье, 1 — понедельник, … 6 — суббота.
            # GitHub рисует сверху вниз: вс, пн, вт, ср, чт, пт, сб.
            weekday = datetime.strptime(day["date"], "%Y-%m-%d").weekday()
            # Python weekday: 0 = Monday … 6 = Sunday → приводим к GitHub-порядку
            row = (weekday + 1) % 7
            y = TOP_PAD + row * (CELL + GAP)

            count = day["contributionCount"]
            level = level_to_int(day["contributionLevel"])
            color = LEVEL_COLORS[level]

            parts.append(
                f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="2" '
                f'fill="{color}">'
                f'<title>{day["date"]}: {count}</title>'
                f'</rect>'
            )

    parts.append("</svg>")
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# Точка входа
# ---------------------------------------------------------------------------

def main():
    calendar = fetch_calendar()
    svg = build_svg(calendar)

    out_dir = "output"
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, "activity.svg")

    with open(out_path, "w", encoding="utf-8") as f:
        f.write(svg)

    print(f"✅ SVG сохранён: {out_path} "
          f"({calendar['totalContributions']} contributions)")


if __name__ == "__main__":
    main()
