"""The drawings: the AGENTEX logo, the metro map, the project line and the departures board.

Each function returns HTML. Colours, sizes and movement are in style.css.
"""
from base64 import b64encode
from datetime import datetime
from html import escape

# The stations: who works there, what they do, their line colour, and which workflow steps happen there.
YELLOW = "#ffd000"  # always means: this needs you
STATIONS = [
    ("Business Analyst", "Writes clear requirements", "#4da3ff", ["analyse"]),
    ("Project Manager", "Splits the work into tasks", "#b28dff", ["plan"]),
    ("Architect", "Designs the structure", "#ff8ac4", ["design"]),
    ("You", "Approve the plan", YELLOW, ["approve_plan"]),
    ("Developer", "Writes the code", "#3ddc97", ["develop", "revise"]),
    ("Code Reviewer", "Looks for bugs and risks", "#ff9f45", ["review"]),
    ("QA Engineer", "Writes and runs tests", "#35d3ea", ["write_tests", "run_tests"]),
    ("Debugger", "Fixes what tests catch", "#ff6259", ["debug"]),
    ("Technical Writer", "Writes guide and report", "#c6dc4b", ["document"]),
    ("You", "Approve the application", YELLOW, ["approve_release"]),
]
COLOURS = {name: colour for name, _, colour, _ in STATIONS}
STATUS = {"running": "Working", "waiting": "Needs you", "completed": "Completed", "failed": "Stopped"}


MOTION = """
@keyframes draw { from { stroke-dashoffset: 1; } to { stroke-dashoffset: 0; } }
@keyframes pop { from { transform: scale(0); } }
@keyframes open { from { transform: scaleY(0); } }
@keyframes ride { from { offset-distance: 0%; opacity: 1; } 55% { offset-distance: 97%; opacity: 1; }
                  57%, 100% { offset-distance: 97%; opacity: 0; } }
path { fill: none; stroke-dasharray: 1; }
@media (prefers-reduced-motion: reduce) { * { animation: none !important; } .train { display: none; } }
"""


def _picture(view, style, shapes, name):
    """Streamlit removes SVG from HTML, so drawings go in as images that carry their own styles."""
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{view}"><style>{MOTION}{style}</style>{shapes}</svg>'
    return f'<img class="{name}" alt="" src="data:image/svg+xml;base64,{b64encode(svg.encode()).decode()}">'


def logo(small=False):
    """AGENTEX, where the X is two tracks crossing at a station."""
    letters = "".join(f'<span style="--n:{i}">{letter}</span>' for i, letter in enumerate("AGENTE"))
    cross = _picture("0 0 70 72", f"""
        path {{ stroke-width: 14; animation: draw .6s .6s both ease-out; }}
        .b {{ stroke: {YELLOW}; animation-delay: .8s; }}
        circle {{ fill: #000; stroke: #f3f2ee; stroke-width: 6; transform-origin: 35px 36px; animation: pop .35s 1.25s both; }}
        """, '<path stroke="#f3f2ee" pathLength="1" d="M8 3 62 69"/><path class="b" pathLength="1" d="M62 3 8 69"/>'
        '<circle cx="35" cy="36" r="10"/>', "cross")
    return f'<div class="logo{" small" if small else ""}" role="img" aria-label="AGENTEX">{letters}{cross}</div>'


def metro_map():
    """Eight agents, eight lines, one destination."""
    agents = [station for station in STATIONS if station[0] != "You"]
    tracks, trains, stops, names = [], [], [], []
    for i, (name, _, colour, _) in enumerate(agents):
        start, end = 70 + i * 108, 399 + i * 14  # where the line begins, and its place in the shared trunk
        path = f"M-20 {start} H{690 - abs(end - start)} L690 {end} H980"
        stop = 90 + (i % 3) * 70
        tracks.append(f'<path class="track" pathLength="1" stroke="{colour}" style="--n:{i}" d="{path}"/>')
        trains.append(f'<rect class="train" x="-13" y="-4.5" width="26" height="9" rx="4.5" '
                      f"style=\"--n:{i};offset-path:path('{path}')\"/>")
        stops.append(f'<circle cx="{stop}" cy="{start}" r="10" style="--n:{i};transform-origin:{stop}px {start}px"/>')
        # Names are ordinary text on top of the drawing, so they use the page's font.
        names.append(f'<span style="--n:{i};left:{stop / 10 - 1}%;top:{(start - 48) / 9}%">{name}</span>')
    drawing = _picture("0 0 1000 900", """
        .track { stroke-width: 9; stroke-linejoin: round; animation: draw 1.8s calc(var(--n) * 90ms) both cubic-bezier(.5, 0, .2, 1); }
        .train { fill: #fff; animation: ride 7s calc(2s + var(--n) * 1.15s) infinite cubic-bezier(.45, .05, .5, .95) backwards; }
        circle { fill: #000; stroke: #fff; stroke-width: 5; animation: pop .4s calc(.5s + var(--n) * 90ms) both; }
        .hub { fill: #000; stroke: #fff; stroke-width: 7; transform-origin: 974px 448px; animation: open .5s 1.9s both; }
        """, "".join(tracks + trains) + '<rect class="hub" x="958" y="380" width="32" height="136" rx="16"/>'
        + "".join(stops), "drawing")
    return f'<div class="metro">{drawing}{"".join(names)}</div>'


def ribbon():
    """The eight lines running side by side under the header."""
    stripes = "".join(f'<i style="--c:{s[2]}"></i>' for s in STATIONS if s[0] != "You")
    return f'<div class="ribbon" aria-hidden="true">{stripes}<b></b></div>'


def _position(step, status):
    if status == "completed":
        return len(STATIONS)
    return next((i for i, station in enumerate(STATIONS) if step in station[3]), -1)


def line(step=None, status=None):
    """The project's journey. Without a step it is simply a map of the team."""
    current = _position(step, status)
    stops = []
    for i, (name, job, colour, _) in enumerate(STATIONS):
        state = "" if step is None else "done" if i < current else f"now {status}" if i == current else "next"
        you = " you" if name == "You" else ""
        here = ' aria-current="step"' if i == current else ""
        stops.append(f'<li class="{state}{you}" style="--c:{colour};--n:{i}"{here}><i></i><b>{name}</b>'
                     f'<span>{job}</span></li>')
    return f'<ol class="line{" map" if step is None else ""}">{"".join(stops)}</ol>'


def log(events):
    """What the team did, newest first."""
    rows = []
    for event in reversed(events):
        time = datetime.fromisoformat(event["time"]).astimezone().strftime("%H:%M")
        you = ' class="you"' if event["agent"] == "You" else ""
        # Agents write these messages, so they are escaped before going into the page.
        rows.append(f'<li{you} style="--c:{COLOURS.get(event["agent"], "#fff")}"><time>{time}</time>'
                    f'<b>{escape(event["agent"])}</b><p>{escape(event["message"])}</p></li>')
    return f'<ol class="log">{"".join(rows)}</ol>'


def _flaps(text):
    return "".join(f'<span style="--n:{i}">{character}</span>' for i, character in enumerate(text))


def totals(projects):
    """How many projects are in each state, on flip counters."""
    cells = [("Projects", len(projects), "")]
    for status, label in STATUS.items():
        cells.append((label, sum(p["status"] == status for p in projects), status))
    return '<dl class="totals">' + "".join(
        f'<div class="{style if number else ""}"><dt>{label}</dt><dd aria-label="{number}">'
        f'{_flaps(f"{number:02}")}</dd></div>' for label, number, style in cells) + "</dl>"


def departure(project, row):
    """One project on the departures board."""
    current = _position(project["step"], project["status"])
    dots = "".join(f'<i class="{"on" if i < current else "at" if i == current else ""}" style="--c:{station[2]}"></i>'
                   for i, station in enumerate(STATIONS))
    if project["status"] == "completed":
        place = "Arrived"
    else:
        place = STATIONS[current][0] if STATIONS[current][0] != "You" else STATIONS[current][1]
    tests = {True: "Tests pass", False: "Tests fail"}.get(project["tests_passed"], "Not tested yet")
    made = datetime.fromisoformat(project["created_at"]).astimezone().strftime("%d %b, %H:%M")
    return (f'<div class="departure {project["status"]}" style="--n:{row}"><time>{made}</time>'
            f'<div><b>{escape(project["name"])}</b><small>{tests}</small></div>'
            f'<div><span class="dots" aria-hidden="true">{dots}</span><small>{place}</small></div>'
            f'<strong>{STATUS[project["status"]]}</strong></div>')
