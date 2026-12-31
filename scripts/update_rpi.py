#!/usr/bin/env python3
"""
Fetches live 2027 D1 Men's College Basketball RPI rankings, nitty-gritty resume
metrics (SOS, Q1-Q4, splits, conference records), and conference membership from
WarrenNolan.com, stores daily snapshots, computes diffs, and builds the
76-team NCAA Tournament bracket website & artifact.

Zero external dependencies (Python 3.10+ stdlib only).
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys
import urllib.request
from html import unescape
from pathlib import Path
from zoneinfo import ZoneInfo

BASE_URL = "https://www.warrennolan.com"
SEASON = "2027"
RPI_URL = f"{BASE_URL}/mens-college-basketball/d1/{SEASON}/rpi/rankings"
NG_URL = f"{BASE_URL}/mens-college-basketball/d1/{SEASON}/rpi/nitty-gritty-report"
CONF_URL = f"{BASE_URL}/mens-college-basketball/d1/{SEASON}/conference/standings-all"

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
SNAPSHOTS_DIR = DATA_DIR / "snapshots"
WEB_DIR = ROOT_DIR / "web"
TEMPLATE_PATH = WEB_DIR / "template.html"
OUTPUT_HTML_PATH = WEB_DIR / "index.html"
ARTIFACT_PATH_ENV = os.environ.get("NCAA_ARTIFACT_HTML_PATH", "")
DEFAULT_ARTIFACT_PATH = Path(
    "/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/"
    "11d74800-47fc-47b1-825c-1a81184d81ae/ncaa_bracket_76.html"
)

ET_TZ = ZoneInfo("America/New_York")
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)


def fetch_html(url: str) -> str:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        charset = resp.headers.get_content_charset() or "utf-8"
        return resp.read().decode(charset, errors="replace")


def strip_tags(raw: str) -> str:
    return unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", raw))).strip()


def parse_delta(text: str) -> int | None:
    t = text.strip()
    if not t:
        return None
    m = re.search(r"([+-]?\d+)", t)
    return int(m.group(1)) if m else None


def parse_rpi_rankings(html: str) -> tuple[list[dict], str]:
    delta_note = ""
    dm = re.search(r"RPI Delta\s*(?:</b>)?\s*is the change[^<]*(?:<b>([^<]+)</b>)?", html, re.I)
    if dm:
        delta_note = strip_tags(dm.group(0))
    else:
        dm2 = re.search(r"since\s*<b>([^<]+)</b>", html, re.I)
        if dm2:
            delta_note = f"Change since {strip_tags(dm2.group(1))}"

    teams: list[dict] = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", html, re.S):
        tds = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
        if len(tds) != 5:
            continue
        rank_str = strip_tags(tds[0])
        if not rank_str.isdigit():
            continue

        name_m = re.search(r'class="team-name">([^<]+)</span>', tds[1])
        team_name = unescape(name_m.group(1)).strip() if name_m else strip_tags(tds[1])

        href_m = re.search(r'href="([^"]+)"', tds[1])
        schedule_url = (BASE_URL + href_m.group(1)) if href_m and href_m.group(1).startswith("/") else ""

        logo_m = re.search(r'<img[^>]+src="([^"]+)"', tds[1])
        logo_url = (BASE_URL + logo_m.group(1)) if logo_m and logo_m.group(1).startswith("/") else ""

        record = strip_tags(tds[2])
        rpi_str = strip_tags(tds[3])
        try:
            rpi_val = float(rpi_str)
        except ValueError:
            rpi_val = 0.0

        delta_val = parse_delta(strip_tags(tds[4]))

        teams.append(
            {
                "rank": int(rank_str),
                "team": team_name,
                "record": record,
                "rpi": rpi_val,
                "rpiStr": f"{rpi_val:.4f}",
                "delta": delta_val if delta_val is not None else 0,
                "scheduleUrl": schedule_url,
                "logoUrl": logo_url,
            }
        )

    teams.sort(key=lambda x: x["rank"])
    return teams, delta_note


def parse_nitty_gritty(html: str) -> dict[str, dict]:
    """Return mapping of team_name -> resume metrics dict."""
    metrics: dict[str, dict] = {}
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", html, re.S):
        tds = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
        if len(tds) < 15:
            continue
        rank_str = strip_tags(tds[0])
        if not rank_str.isdigit():
            continue

        name_m = re.search(r'class="team-name">([^<]+)</span>', tds[1])
        if not name_m:
            continue
        team_name = unescape(name_m.group(1)).strip()

        all_txt = strip_tags(tds[1])
        after = all_txt.replace(team_name, "", 1).strip()
        cm = re.match(r"^(.*?)\s*\(([\d-]+)\)$", after)
        if cm:
            conference, conf_record = cm.group(1).strip(), cm.group(2).strip()
        else:
            conference, conf_record = after, ""

        # Check column layout:
        # 0:RPI, 1:Team/Conf, 2:spacer?, 3:Record, 4:SOS, 5:NC Rec, 6:NC RPI, 7:NC SOS,
        # 8:Home, 9:Road, 10:Neutral, 11:Q1, 12:Q2, 13:Q3, 14:Q4, 15:Avg RPI Ws, 16:Avg RPI Ls
        offset = 1 if strip_tags(tds[2]) == "" else 0

        def get_col(idx: int) -> str:
            real_idx = idx + offset
            return strip_tags(tds[real_idx]) if real_idx < len(tds) else ""

        def parse_opt_int(val: str) -> int | None:
            return int(val) if val.isdigit() else None

        metrics[team_name] = {
            "conference": conference,
            "confRecord": conf_record,
            "sos": parse_opt_int(get_col(3)),
            "ncRecord": get_col(4),
            "ncRpi": parse_opt_int(get_col(5)),
            "ncSos": parse_opt_int(get_col(6)),
            "home": get_col(7),
            "road": get_col(8),
            "neutral": get_col(9),
            "q1": get_col(10),
            "q2": get_col(11),
            "q3": get_col(12),
            "q4": get_col(13),
            "avgWinRpi": parse_opt_int(get_col(14)),
            "avgLossRpi": parse_opt_int(get_col(15)),
        }
    return metrics


def parse_conference_standings(html: str) -> dict[str, dict]:
    """Fallback conference + conf record mapping for teams absent from nitty-gritty."""
    mapping: dict[str, dict] = {}
    blocks = re.split(r"<h[23][^>]*>", html)
    for b in blocks[1:]:
        heading = strip_tags(b.split("</h", 1)[0])
        if not heading or heading.lower().startswith("select "):
            continue
        # Only parse the table immediately inside this block
        tm = re.search(r"<table[^>]*>.*?</table>", b, re.S)
        if not tm:
            continue
        for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", tm.group(0), re.S):
            tds = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
            if not tds:
                continue
            name_m = re.search(r'class="team-name">([^<]+)</span>', tr)
            if not name_m:
                continue
            team_name = unescape(name_m.group(1)).strip()
            # Usually conference record is first numeric W-L column
            conf_rec = ""
            for td in tds[1:4]:
                val = strip_tags(td)
                if re.match(r"^\d+-\d+$", val):
                    conf_rec = val
                    break
            mapping[team_name] = {"conference": heading, "confRecord": conf_rec}
    return mapping


def compute_field_76_autobids(teams: list[dict]) -> list[str]:
    """Compute default 76-team field (32 conference auto-bids + 44 at-large)."""
    confs_seen: set[str] = set()
    auto_bids: list[dict] = []
    for t in teams:
        conf = t.get("conference") or ""
        if conf and conf != "Independent" and conf not in confs_seen:
            confs_seen.add(conf)
            auto_bids.append(t)
    auto_names = {t["team"] for t in auto_bids}
    at_large_needed = max(0, 76 - len(auto_bids))
    at_large = [t for t in teams if t["team"] not in auto_names][:at_large_needed]
    field = sorted(auto_bids + at_large, key=lambda x: x["rank"])
    return [t["team"] for t in field]


def load_previous_snapshot(current_date: str) -> dict | None:
    if not SNAPSHOTS_DIR.exists():
        return None
    files = sorted(p for p in SNAPSHOTS_DIR.glob("*.json") if p.stem < current_date)
    if not files:
        return None
    try:
        return json.loads(files[-1].read_text(encoding="utf-8"))
    except Exception:
        return None


def compute_diff(teams: list[dict], prev: dict | None, current_field: set[str]) -> dict:
    if not prev or not prev.get("teams"):
        return {
            "hasPrevious": False,
            "previousDate": None,
            "enteredField": [],
            "exitedField": [],
            "biggestRiser": None,
            "biggestFaller": None,
        }

    prev_teams = {t["team"]: t for t in prev["teams"]}
    prev_field = set(prev.get("fieldAutoBids76") or [t["team"] for t in prev["teams"][:76]])

    entered = sorted(current_field - prev_field, key=lambda n: next((t["rank"] for t in teams if t["team"] == n), 999))
    exited = sorted(prev_field - current_field, key=lambda n: next((t["rank"] for t in teams if t["team"] == n), 999))

    movers = []
    for t in teams:
        p = prev_teams.get(t["team"])
        if p:
            change = p["rank"] - t["rank"]  # positive = moved up
            movers.append({"team": t["team"], "rank": t["rank"], "change": change, "prevRank": p["rank"]})

    movers.sort(key=lambda m: m["change"], reverse=True)
    biggest_riser = movers[0] if movers and movers[0]["change"] > 0 else None
    biggest_faller = movers[-1] if movers and movers[-1]["change"] < 0 else None

    return {
        "hasPrevious": True,
        "previousDate": prev.get("dateET"),
        "enteredField": entered,
        "exitedField": exited,
        "biggestRiser": biggest_riser,
        "biggestFaller": biggest_faller,
    }


def list_snapshot_summaries() -> list[dict]:
    if not SNAPSHOTS_DIR.exists():
        return []
    items = []
    for p in sorted(SNAPSHOTS_DIR.glob("*.json"), reverse=True):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            top = d["teams"][0] if d.get("teams") else {}
            items.append(
                {
                    "dateET": d.get("dateET", p.stem),
                    "updatedAtDisplay": d.get("updatedAtDisplay", p.stem),
                    "teamCount": len(d.get("teams", [])),
                    "topTeam": top.get("team", ""),
                    "topRpi": top.get("rpiStr", ""),
                    "diff": d.get("diff", {}),
                }
            )
        except Exception:
            continue
    return items[:30]


def inject_data_into_html(template: str, payload: dict) -> str:
    safe_json = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    marker = "/*__NCAA_RPI_DATA__*/"
    if marker in template:
        return template.replace(marker, f"window.__NCAA_RPI_DATA__ = {safe_json};")
    return template


def main() -> int:
    use_cached = "--use-cached" in sys.argv
    now_et = dt.datetime.now(ET_TZ)
    date_et = now_et.strftime("%Y-%m-%d")
    updated_display = now_et.strftime("%a, %b %-d, %Y at %-I:%M %p ET")

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    SNAPSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    WEB_DIR.mkdir(parents=True, exist_ok=True)

    print(f"[{updated_display}] Fetching WarrenNolan {SEASON} D1 RPI data...")
    if use_cached and Path("/tmp/wn_rpi.html").exists():
        rpi_html = Path("/tmp/wn_rpi.html").read_text(encoding="utf-8", errors="replace")
        ng_html = Path("/tmp/wn_ng.html").read_text(encoding="utf-8", errors="replace") if Path("/tmp/wn_ng.html").exists() else ""
        conf_html = Path("/tmp/wn_conf.html").read_text(encoding="utf-8", errors="replace") if Path("/tmp/wn_conf.html").exists() else ""
    else:
        rpi_html = fetch_html(RPI_URL)
        try:
            ng_html = fetch_html(NG_URL)
        except Exception as exc:
            print(f"Warning: could not fetch nitty-gritty report: {exc}", file=sys.stderr)
            ng_html = ""
        try:
            conf_html = fetch_html(CONF_URL)
        except Exception as exc:
            print(f"Warning: could not fetch conference standings: {exc}", file=sys.stderr)
            conf_html = ""

    teams, delta_note = parse_rpi_rankings(rpi_html)
    if len(teams) < 300:
        raise RuntimeError(f"Expected 300+ D1 teams from WarrenNolan, got {len(teams)}. Aborting overwrite.")

    ng_metrics = parse_nitty_gritty(ng_html) if ng_html else {}
    conf_fallback = parse_conference_standings(conf_html) if conf_html else {}

    # Merge resume metrics + conference info onto every team
    conferences = set()
    for t in teams:
        name = t["team"]
        m = ng_metrics.get(name)
        cf = conf_fallback.get(name)
        if m:
            t.update(m)
        else:
            t.update(
                {
                    "conference": cf["conference"] if cf else "Other",
                    "confRecord": cf["confRecord"] if cf else "",
                    "sos": None,
                    "ncRecord": "",
                    "ncRpi": None,
                    "ncSos": None,
                    "home": "",
                    "road": "",
                    "neutral": "",
                    "q1": "",
                    "q2": "",
                    "q3": "",
                    "q4": "",
                    "avgWinRpi": None,
                    "avgLossRpi": None,
                }
            )
        if not t["conference"] and cf:
            t["conference"] = cf["conference"]
            t["confRecord"] = cf["confRecord"]
        if t["conference"]:
            conferences.add(t["conference"])

    field_auto_bids_76 = compute_field_76_autobids(teams)
    prev_snapshot = load_previous_snapshot(date_et)
    diff = compute_diff(teams, prev_snapshot, set(field_auto_bids_76))

    snapshot_payload = {
        "season": SEASON,
        "sourceUrl": RPI_URL,
        "nittyGrittyUrl": NG_URL,
        "dateET": date_et,
        "updatedAtISO": now_et.isoformat(),
        "updatedAtDisplay": updated_display,
        "deltaNote": delta_note,
        "conferenceCount": len(conferences),
        "conferences": sorted(conferences),
        "fieldSize": 76,
        "fieldAutoBids76": field_auto_bids_76,
        "diff": diff,
        "teams": teams,
    }

    snapshot_file = SNAPSHOTS_DIR / f"{date_et}.json"
    snapshot_file.write_text(json.dumps(snapshot_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    # Add snapshot history index to latest.json (and injected HTML)
    history = list_snapshot_summaries()
    latest_payload = {**snapshot_payload, "history": history}
    (DATA_DIR / "latest.json").write_text(json.dumps(latest_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    # Regenerate HTML outputs if template exists
    if TEMPLATE_PATH.exists():
        template = TEMPLATE_PATH.read_text(encoding="utf-8")
        built_html = inject_data_into_html(template, latest_payload)
        OUTPUT_HTML_PATH.write_text(built_html, encoding="utf-8")
        print(f"Built site: {OUTPUT_HTML_PATH} ({len(built_html):,} bytes)")

        # Keep artifact HTML synced too (using artifact template if present)
        artifact_path = Path(ARTIFACT_PATH_ENV) if ARTIFACT_PATH_ENV else DEFAULT_ARTIFACT_PATH
        artifact_template_path = WEB_DIR / "artifact_template.html"
        if artifact_template_path.exists() and artifact_path.parent.exists():
            art_html = inject_data_into_html(artifact_template_path.read_text(encoding="utf-8"), latest_payload)
            artifact_path.write_text(art_html, encoding="utf-8")
            print(f"Updated artifact: {artifact_path} ({len(art_html):,} bytes)")

    print(
        f"Saved {len(teams)} teams across {len(conferences)} conferences -> {snapshot_file.name} "
        f"(Top team: #{teams[0]['rank']} {teams[0]['team']} {teams[0]['rpiStr']})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
