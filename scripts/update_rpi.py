#!/usr/bin/env python3
"""
Fetches live 2027 D1 Men's College Basketball:
  1. RPI rankings, nitty-gritty resume metrics (SOS, Q1-Q4, splits), and conferences
     from WarrenNolan.com
  2. Official WAB (Wins Above Bubble) rankings from NCAA.com

Matches all 365 D1 teams cleanly across both sources, stores daily snapshots,
computes day-over-day diffs for both RPI and WAB, and rebuilds the 76-team
NCAA Tournament bracket website and artifact.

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
WAB_URL = "https://www.ncaa.com/rankings/basketball-men/d1/ncaa-mens-basketball-wab-ranking"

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

# Explicit NCAA.com -> WarrenNolan.com team name aliases
NCAA_TO_WN_ALIASES = {
    "a&m-corpus christi": "Texas A&M-Corpus Christi",
    "alcorn": "Alcorn State",
    "app state": "Appalachian State",
    "ark.-pine bluff": "Arkansas-Pine Bluff",
    "army west point": "Army",
    "boston u.": "Boston University",
    "central ark.": "Central Arkansas",
    "central conn. st.": "Central Connecticut",
    "central mich.": "Central Michigan",
    "charleston so.": "Charleston Southern",
    "col. of charleston": "Charleston",
    "csu bakersfield": "Cal State Bakersfield",
    "csun": "Cal State Northridge",
    "detroit mercy": "Detroit",
    "eastern ill.": "Eastern Illinois",
    "eastern ky.": "Eastern Kentucky",
    "eastern mich.": "Eastern Michigan",
    "eastern wash.": "Eastern Washington",
    "etsu": "East Tennessee State",
    "fdu": "Fairleigh Dickinson",
    "fla. atlantic": "FAU",
    "ga. southern": "Georgia Southern",
    "grambling": "Grambling State",
    "iu indy": "IU Indianapolis",
    "kansas city": "UMKC",
    "lamar university": "Lamar",
    "liu": "Long Island",
    "lmu (ca)": "Loyola-Marymount",
    "loyola chicago": "Loyola-Chicago",
    "loyola maryland": "Loyola-Maryland",
    "massachusetts": "UMass",
    "middle tenn.": "Middle Tennessee",
    "mississippi val.": "Mississippi Valley State",
    "mount st. mary's": "Mount Saint Mary's",
    "n.c. a&t": "North Carolina A&T",
    "n.c. central": "North Carolina Central",
    "nc state": "North Carolina State",
    "niu": "Northern Illinois",
    "north ala.": "North Alabama",
    "northern ariz.": "Northern Arizona",
    "northern colo.": "Northern Colorado",
    "northern ky.": "Northern Kentucky",
    "prairie view": "Prairie View A&M",
    "presbyterian": "Presbyterian College",
    "queens (nc)": "Queens",
    "saint mary's (ca)": "Saint Mary's College",
    "sam houston": "Sam Houston State",
    "seattle u": "Seattle University",
    "sfa": "Stephen F. Austin",
    "south fla.": "South Florida",
    "southeast mo. st.": "Southeast Missouri",
    "southeastern la.": "Southeastern Louisiana",
    "southern california": "USC",
    "southern ill.": "Southern Illinois",
    "southern ind.": "Southern Indiana",
    "southern u.": "Southern",
    "st. bonaventure": "Saint Bonaventure",
    "st. john's (ny)": "Saint John's",
    "st. thomas (mn)": "Saint Thomas",
    "ualbany": "Albany",
    "uconn": "Connecticut",
    "uiw": "Incarnate Word",
    "umass lowell": "UMass-Lowell",
    "umes": "Maryland Eastern Shore",
    "unc greensboro": "UNCG",
    "uni": "Northern Iowa",
    "usc upstate": "South Carolina Upstate",
    "ut arlington": "UTA",
    "ut martin": "Tennessee-Martin",
    "west ga.": "West Georgia",
    "western caro.": "Western Carolina",
    "western ill.": "Western Illinois",
    "western ky.": "Western Kentucky",
    "western mich.": "Western Michigan",
}

NCAA_CONF_TO_WN = {
    "CAA": "Coastal Athletic",
    "CUSA": "Conference USA",
    "Horizon": "Horizon League",
    "MAC": "Mid-American",
    "MVC": "Missouri Valley",
    "OVC": "Ohio Valley",
    "Patriot": "Patriot League",
    "SoCon": "Southern",
    "Summit League": "The Summit League",
    "UAC": "United Athletic",
    "WCC": "West Coast",
}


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


def normalize_team_key(name: str) -> str:
    s = name.lower().strip()
    s = s.replace("cal st.", "cal state")
    s = re.sub(r"\bst\.", "state", s)
    s = re.sub(r"\bsaint\b", "st", s)
    s = re.sub(r"[^a-z0-9]", "", s)
    return s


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
            conf_rec = ""
            for td in tds[1:4]:
                val = strip_tags(td)
                if re.match(r"^\d+-\d+$", val):
                    conf_rec = val
                    break
            mapping[team_name] = {"conference": heading, "confRecord": conf_rec}
    return mapping


def parse_ncaa_wab(html: str) -> tuple[list[dict], str]:
    """Parse NCAA.com WAB rankings table: Rank, School, Conf, WAB."""
    through_text = ""
    tm_note = re.search(r"(Through Games[^<]+)", html, re.I)
    if tm_note:
        through_text = strip_tags(tm_note.group(1))

    tables = re.findall(r"<table[^>]*>.*?</table>", html, re.S)
    if not tables:
        return [], through_text

    rows: list[dict] = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", tables[0], re.S):
        tds = [strip_tags(td) for td in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        if len(tds) != 4 or not tds[0].isdigit():
            continue
        try:
            wab_val = float(tds[3])
        except ValueError:
            wab_val = 0.0
        rows.append(
            {
                "wabRank": int(tds[0]),
                "school": tds[1],
                "confRaw": tds[2],
                "wab": wab_val,
                "wabStr": f"{wab_val:+.2f}" if wab_val > 0 else f"{wab_val:.2f}",
            }
        )
    rows.sort(key=lambda x: x["wabRank"])
    return rows, through_text


def merge_wab_with_rpi(rpi_teams: list[dict], wab_rows: list[dict], prev_snapshot: dict | None) -> tuple[list[dict], list[str]]:
    """
    Attach wabRank/wab/wabStr to each RPI team AND build a WAB-sorted teams list
    with the same schema (rank=wabRank, delta=rank change vs previous WAB snapshot).
    """
    wn_by_exact = {t["team"]: t for t in rpi_teams}
    wn_by_norm = {normalize_team_key(t["team"]): t for t in rpi_teams}

    prev_wab_map = {}
    if prev_snapshot:
        for pt in prev_snapshot.get("wabTeams", []):
            prev_wab_map[pt["team"]] = pt

    unmatched: list[str] = []
    wab_teams: list[dict] = []

    for wr in wab_rows:
        school = wr["school"]
        low = school.lower().strip()
        target = None
        if school in wn_by_exact:
            target = wn_by_exact[school]
        elif low in NCAA_TO_WN_ALIASES and NCAA_TO_WN_ALIASES[low] in wn_by_exact:
            target = wn_by_exact[NCAA_TO_WN_ALIASES[low]]
        else:
            nk = normalize_team_key(school)
            if nk in wn_by_norm:
                target = wn_by_norm[nk]

        if target:
            target["wabRank"] = wr["wabRank"]
            target["wab"] = wr["wab"]
            target["wabStr"] = wr["wabStr"]

            prev_t = prev_wab_map.get(target["team"])
            wab_delta = (prev_t["rank"] - wr["wabRank"]) if prev_t else 0

            entry = dict(target)
            entry["rpiRank"] = target["rank"]
            entry["rpiDelta"] = target["delta"]
            entry["rank"] = wr["wabRank"]
            entry["delta"] = wab_delta
            entry["wabRank"] = wr["wabRank"]
            entry["wab"] = wr["wab"]
            entry["wabStr"] = wr["wabStr"]
            wab_teams.append(entry)
        else:
            unmatched.append(school)
            conf_mapped = NCAA_CONF_TO_WN.get(wr["confRaw"], wr["confRaw"])
            wab_teams.append(
                {
                    "rank": wr["wabRank"],
                    "rpiRank": None,
                    "team": school,
                    "conference": conf_mapped,
                    "confRecord": "",
                    "record": "",
                    "rpi": 0.0,
                    "rpiStr": "–",
                    "delta": 0,
                    "wabRank": wr["wabRank"],
                    "wab": wr["wab"],
                    "wabStr": wr["wabStr"],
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
                    "scheduleUrl": WAB_URL,
                    "logoUrl": "",
                }
            )

    wab_teams.sort(key=lambda x: x["rank"])
    return wab_teams, unmatched


def compute_field_76_autobids(teams: list[dict]) -> list[str]:
    """Compute official 76-team field (32 conference auto-bids + 44 at-large)."""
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


def compute_diff(teams: list[dict], prev_teams_list: list[dict], prev_field_list: list[str], prev_date: str | None, current_field: set[str]) -> dict:
    if not prev_teams_list:
        return {
            "hasPrevious": False,
            "previousDate": None,
            "enteredField": [],
            "exitedField": [],
            "biggestRiser": None,
            "biggestFaller": None,
        }

    prev_teams = {t["team"]: t for t in prev_teams_list}
    prev_field = set(prev_field_list or [t["team"] for t in prev_teams_list[:76]])

    entered = sorted(current_field - prev_field, key=lambda n: next((t["rank"] for t in teams if t["team"] == n), 999))
    exited = sorted(prev_field - current_field, key=lambda n: next((t["rank"] for t in teams if t["team"] == n), 999))

    movers = []
    for t in teams:
        p = prev_teams.get(t["team"])
        if p:
            change = p["rank"] - t["rank"]
            movers.append({"team": t["team"], "rank": t["rank"], "change": change, "prevRank": p["rank"]})

    movers.sort(key=lambda m: m["change"], reverse=True)
    biggest_riser = movers[0] if movers and movers[0]["change"] > 0 else None
    biggest_faller = movers[-1] if movers and movers[-1]["change"] < 0 else None

    return {
        "hasPrevious": True,
        "previousDate": prev_date,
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
            wtop = d["wabTeams"][0] if d.get("wabTeams") else {}
            items.append(
                {
                    "dateET": d.get("dateET", p.stem),
                    "updatedAtDisplay": d.get("updatedAtDisplay", p.stem),
                    "teamCount": len(d.get("teams", [])),
                    "topTeam": top.get("team", ""),
                    "topRpi": top.get("rpiStr", ""),
                    "wabTeamCount": len(d.get("wabTeams", [])),
                    "wabTopTeam": wtop.get("team", ""),
                    "wabTopScore": wtop.get("wabStr", ""),
                    "diff": d.get("diff", {}),
                    "wabDiff": d.get("wabDiff", {}),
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

    print(f"[{updated_display}] Fetching WarrenNolan {SEASON} D1 RPI & NCAA WAB data...")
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

    if use_cached and Path("/tmp/ncaa_wab.html").exists():
        wab_html = Path("/tmp/ncaa_wab.html").read_text(encoding="utf-8", errors="replace")
    else:
        try:
            wab_html = fetch_html(WAB_URL)
        except Exception as exc:
            print(f"Warning: could not fetch NCAA WAB rankings: {exc}", file=sys.stderr)
            wab_html = ""

    teams, delta_note = parse_rpi_rankings(rpi_html)
    if len(teams) < 300:
        raise RuntimeError(f"Expected 300+ D1 teams from WarrenNolan, got {len(teams)}. Aborting overwrite.")

    ng_metrics = parse_nitty_gritty(ng_html) if ng_html else {}
    conf_fallback = parse_conference_standings(conf_html) if conf_html else {}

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

    prev_snapshot = load_previous_snapshot(date_et)

    # Parse & merge NCAA.com WAB rankings (fallback to previous snapshot WAB if temporarily unavailable)
    wab_rows, wab_through = parse_ncaa_wab(wab_html) if wab_html else ([], "")
    if len(wab_rows) >= 300:
        wab_teams, wab_unmatched = merge_wab_with_rpi(teams, wab_rows, prev_snapshot)
        if wab_unmatched:
            print(f"Warning: {len(wab_unmatched)} unmatched WAB teams: {wab_unmatched[:10]}", file=sys.stderr)
    elif prev_snapshot and prev_snapshot.get("wabTeams"):
        print("Warning: using previous snapshot WAB rankings.", file=sys.stderr)
        wab_teams = prev_snapshot["wabTeams"]
        wab_through = prev_snapshot.get("wabThrough", "")
    else:
        wab_teams = []

    field_auto_bids_76 = compute_field_76_autobids(teams)
    field_wab_auto_bids_76 = compute_field_76_autobids(wab_teams) if wab_teams else []

    diff = compute_diff(
        teams,
        prev_snapshot.get("teams", []) if prev_snapshot else [],
        prev_snapshot.get("fieldAutoBids76", []) if prev_snapshot else [],
        prev_snapshot.get("dateET") if prev_snapshot else None,
        set(field_auto_bids_76),
    )
    wab_diff = compute_diff(
        wab_teams,
        prev_snapshot.get("wabTeams", []) if prev_snapshot else [],
        prev_snapshot.get("fieldWabAutoBids76", []) if prev_snapshot else [],
        prev_snapshot.get("dateET") if prev_snapshot else None,
        set(field_wab_auto_bids_76),
    ) if wab_teams else {
        "hasPrevious": False,
        "previousDate": None,
        "enteredField": [],
        "exitedField": [],
        "biggestRiser": None,
        "biggestFaller": None,
    }

    snapshot_payload = {
        "season": SEASON,
        "sourceUrl": RPI_URL,
        "nittyGrittyUrl": NG_URL,
        "wabSourceUrl": WAB_URL,
        "wabThrough": wab_through,
        "dateET": date_et,
        "updatedAtISO": now_et.isoformat(),
        "updatedAtDisplay": updated_display,
        "deltaNote": delta_note,
        "conferenceCount": len(conferences),
        "conferences": sorted(conferences),
        "fieldSize": 76,
        "fieldAutoBids76": field_auto_bids_76,
        "fieldWabAutoBids76": field_wab_auto_bids_76,
        "diff": diff,
        "wabDiff": wab_diff,
        "teams": teams,
        "wabTeams": wab_teams,
    }

    snapshot_file = SNAPSHOTS_DIR / f"{date_et}.json"
    snapshot_file.write_text(json.dumps(snapshot_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    history = list_snapshot_summaries()
    latest_payload = {**snapshot_payload, "history": history}
    (DATA_DIR / "latest.json").write_text(json.dumps(latest_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    if TEMPLATE_PATH.exists():
        template = TEMPLATE_PATH.read_text(encoding="utf-8")
        built_html = inject_data_into_html(template, latest_payload)
        OUTPUT_HTML_PATH.write_text(built_html, encoding="utf-8")
        print(f"Built site: {OUTPUT_HTML_PATH} ({len(built_html):,} bytes)")

        artifact_path = Path(ARTIFACT_PATH_ENV) if ARTIFACT_PATH_ENV else DEFAULT_ARTIFACT_PATH
        artifact_template_path = WEB_DIR / "artifact_template.html"
        if artifact_template_path.exists() and artifact_path.parent.exists():
            art_html = inject_data_into_html(artifact_template_path.read_text(encoding="utf-8"), latest_payload)
            artifact_path.write_text(art_html, encoding="utf-8")
            print(f"Updated artifact: {artifact_path} ({len(art_html):,} bytes)")

    wab_top_msg = f", WAB #1: {wab_teams[0]['team']} ({wab_teams[0]['wabStr']})" if wab_teams else ""
    print(
        f"Saved {len(teams)} RPI teams & {len(wab_teams)} WAB teams across {len(conferences)} conferences -> "
        f"{snapshot_file.name} (RPI #1: {teams[0]['team']} {teams[0]['rpiStr']}{wab_top_msg})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
