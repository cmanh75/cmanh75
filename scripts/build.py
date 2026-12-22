"""Draws every SVG in assets/. Text becomes outlines, so nothing depends on installed fonts.

    pip install fonttools brotli
    python scripts/build.py             # redraw from the saved snapshot
    python scripts/build.py --refresh   # pull fresh Codeforces and contribution numbers first
    python scripts/build.py --snake     # refresh and redraw only the snake (the daily workflow)
"""
import json, math, re, sys, urllib.request
from collections import deque
from datetime import date
from pathlib import Path
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen

HERE = Path(__file__).parent
OUT = HERE.parent / 'assets'
CF = HERE / 'data' / 'codeforces.json'
CONTRIB = HERE / 'data' / 'contributions.json'
HANDLE = 'cmanh75'

BG, PANEL, INK, MUTED, FAINT = '#090a14', '#11132180', '#f4f5ff', '#a9aec8', '#7a80a0'
# Codeforces rank ladder: floor rating, name, colour (brightened for a dark ground)
RANKS = [(0, 'Newbie', '#9aa4b8'), (1200, 'Pupil', '#35e08a'), (1400, 'Specialist', '#1fd8e8'),
         (1600, 'Expert', '#5c82ff'), (1900, 'Candidate Master', '#cf5cff')]
GREEN, CYAN, BLUE, VIOLET, PINK = '#35e08a', '#1fd8e8', '#5c82ff', '#cf5cff', '#ff5c9d'

RAINBOW = ['#ff4d6d', '#ff9a3c', '#ffe03f', GREEN, CYAN, BLUE, VIOLET]


class Face:
    def __init__(self, file, **axes):
        f = TTFont(HERE / 'fonts' / file)
        self.font = instantiateVariableFont(f, axes) if axes else f
        self.glyphs, self.cmap = self.font.getGlyphSet(), self.font.getBestCmap()
        self.upm = self.font['head'].unitsPerEm

    def width(self, s, size, track=0):
        return sum(self.glyphs[self.cmap[ord(c)]].width * size / self.upm + track for c in s) - track

    def text(self, x, y, s, size, fill=INK, anchor='start', track=0, extra=''):
        w = self.width(s, size, track)
        x -= {'start': 0, 'middle': w / 2, 'end': w}[anchor]
        k = size / self.upm
        pen = SVGPathPen(self.glyphs, lambda v: f'{v:.1f}'.rstrip('0').rstrip('.'))
        for c in s:
            g = self.glyphs[self.cmap[ord(c)]]
            g.draw(TransformPen(pen, (k, 0, 0, -k, x, y)))
            x += g.width * k + track
        return f'<path fill="{fill}" {extra} d="{pen.getCommands()}"/>'


BOLD = Face('space-grotesk-latin-wght-normal.woff2', wght=700)
BODY = Face('space-grotesk-latin-wght-normal.woff2', wght=500)
MONO = Face('jetbrains-mono-latin-500-normal.woff2')


def save(name, w, h, title, css, defs, body, glows=()):
    g = ''.join(f'<radialGradient id="g{i}"><stop stop-color="{c}" stop-opacity="{min(o * 1.5, .9):.2f}"/><stop offset="1" stop-color="{c}" stop-opacity="0"/></radialGradient>'
                for i, (_, _, _, c, o) in enumerate(glows))
    blobs = ''.join(f'<circle class="glow" style="animation-delay:-{i * 5}s" cx="{x}" cy="{y}" r="{r}" fill="url(#g{i})"/>'
                    for i, (x, y, r, _, _) in enumerate(glows))
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img"><title>{title}</title>
<style>.glow{{animation:drift 14s ease-in-out infinite alternate}}@keyframes drift{{to{{transform:translate(50px,-24px)}}}}
.edge{{animation:edge 7s linear infinite}}@keyframes edge{{to{{stroke-dashoffset:-1}}}}
{css}
@media (prefers-reduced-motion:reduce){{*{{animation-play-state:paused!important}}.once{{animation:none!important}}.motion{{display:none}}}}</style>
<defs><clipPath id="frame"><rect width="{w}" height="{h}" rx="22"/></clipPath>{g}{defs}
<linearGradient id="edge" x2="1" y2="1">{''.join(f'<stop offset="{i / 6:.3f}" stop-color="{c}"/>' for i, c in enumerate(RAINBOW))}</linearGradient></defs>
<g clip-path="url(#frame)"><rect width="{w}" height="{h}" fill="{BG}"/>{blobs}
{body}</g><rect x=".75" y=".75" width="{w - 1.5}" height="{h - 1.5}" rx="21.5" fill="none" stroke="url(#edge)" stroke-opacity=".5" stroke-width="1.5"/>
<rect class="edge" x="1.5" y="1.5" width="{w - 3}" height="{h - 3}" rx="20.5" fill="none" stroke="url(#edge)" stroke-width="3" stroke-linecap="round" pathLength="1" stroke-dasharray=".22 .28"/></svg>'''
    (OUT / name).write_text(svg, encoding='utf-8')
    print(f'{name:16} {len(svg) / 1024:.0f} KB')


def mix(stops, t):
    t = min(max(t, 0), 1) * (len(stops) - 1)
    i = min(int(t), len(stops) - 2)
    a, b = (tuple(int(s[j:j + 2], 16) for j in (1, 3, 5)) for s in stops[i:i + 2])
    return '#' + ''.join(f'{round(p + (q - p) * (t - i)):02x}' for p, q in zip(a, b))


def hero():
    R, cx, cy, T, STEP = 186, 750, 222, 44, 4.3
    flat = json.loads((HERE / 'data' / 'land-dots.json').read_text())
    land = list(zip(flat[::2], flat[1::2]))
    css, dots = [], []

    def spin(name, lat):
        # Orthographic projection: y is fixed per latitude and x is a sine of longitude,
        # so one eased keyframe per row turns the whole globe.
        r = R * math.cos(math.radians(lat))
        css.append(f'@keyframes {name}{{0%{{transform:translateX({-r:.1f}px);opacity:1}}49.9%{{opacity:1}}50%{{transform:translateX({r:.1f}px);opacity:.13}}'
                   f'99.9%{{opacity:.13}}100%{{transform:translateX({-r:.1f}px);opacity:.13}}}}.{name}{{animation:{name} {T}s cubic-bezier(.364,0,.636,1) infinite}}')

    delay = lambda lon: -(((lon - 60 + 90) % 360) / 360) * T
    lat, n = -55.0, 0
    while lat < 82:
        row, k = [], round(360 * math.cos(math.radians(lat)) / STEP)
        near = [p for p in land if abs(p[0] - lat) < 1.3]
        for i in range(k):
            lon = -180 + 360 * i / k
            if any((p[0] - lat) ** 2 + ((p[1] - lon) * math.cos(math.radians(lat))) ** 2 < 1.7 for p in near):
                row.append(lon)
        if row:
            spin(f'r{n}', lat)
            c = mix([CYAN, BLUE, VIOLET, PINK], (lat + 45) / 115)
            y = -R * math.sin(math.radians(lat))
            dots.append(f'<g fill="{c}">' + ''.join(f'<circle class="r{n}" style="animation-delay:{delay(l):.2f}s" cy="{y:.1f}" r="2.5"/>' for l in row) + '</g>')
            n += 1
        lat += STEP
    spin('hn', 21)
    css.append('''.pulse{animation:pulse 2.2s ease-out infinite}@keyframes pulse{from{transform:scale(.4);opacity:1}to{transform:scale(3.4);opacity:0}}
.sheen{animation:sheen 9s linear infinite}@keyframes sheen{to{transform:translateX(-1200px)}}
.role{opacity:0;animation:role 12s infinite}@keyframes role{0%{opacity:0;transform:translateY(12px)}4%,29%{opacity:1;transform:none}33%,100%{opacity:0;transform:translateY(-12px)}}
.star{animation:tw 4s ease-in-out infinite alternate}@keyframes tw{from{opacity:.15}to{opacity:.8}}''')
    hy = -R * math.sin(math.radians(21))
    hanoi = f'''<g class="hn" style="animation-delay:{delay(105.8):.2f}s"><g transform="translate(0 {hy:.1f})"><circle class="pulse" r="7" fill="none" stroke="#fff" stroke-width="1.5"/>
<circle r="5.5" fill="#fff"/><rect x="13" y="-15" width="74" height="30" rx="15" fill="{BG}" fill-opacity=".85"/>{BODY.text(50, 6, 'Hanoi', 19, INK, 'middle')}</g></g>'''
    stars = ''.join(f'<circle class="star" style="animation-delay:-{i * 7 % 40 / 10}s" cx="{(i * 389 + 57) % 1000}" cy="{(i * 211 + 31) % 440}" r="{1 + i % 3 * .4}" fill="#fff"/>' for i in range(46))
    ramp = [GREEN, CYAN, BLUE, VIOLET, PINK, VIOLET, BLUE, CYAN, GREEN]
    # two identical 1200px periods sliding left behind the name, seen through it
    sheen = ''.join(f'<stop offset="{i / 16:.4f}" stop-color="{c}"/>' for i, c in enumerate(ramp + ramp[1:]))
    name = BOLD.text(52, 178, 'Nguyen Phi', 84, '#fff', track=-2.5) + BOLD.text(52, 262, 'Cuong Manh', 84, '#fff', track=-2.5)
    defs = f'<clipPath id="name">{name}</clipPath><linearGradient id="sheen">{sheen}</linearGradient><radialGradient id="sea" cx=".35" cy=".3"><stop stop-color="#28307a" stop-opacity=".75"/><stop offset="1" stop-color="#0b0d20" stop-opacity=".9"/></radialGradient>'
    roles = ['Software Engineer at Viettel Software', 'Candidate Master on Codeforces', 'Java and Spring Boot, React up front']
    body = f'''{stars}{BODY.text(55, 82, "Hi, I'm", 28, MUTED)}
<g clip-path="url(#name)"><rect class="sheen" width="2400" height="300" fill="url(#sheen)"/></g>
{''.join(f'<g class="role" style="animation-delay:{i * 4 - 0.6:.1f}s">{BODY.text(55, 322, r, 27, INK)}</g>' for i, r in enumerate(roles))}
{MONO.text(55, 380, 'manhnpc.com', 21, CYAN)}
<g transform="translate({cx} {cy}) rotate(14)"><circle r="{R + 8}" fill="url(#sea)"/><circle r="{R + 8}" fill="none" stroke="{BLUE}" stroke-opacity=".55" stroke-width="1.5"/>
{''.join(dots)}{hanoi}
<g transform="rotate(-24) scale(1 .28)"><path id="orbit" d="M-222 0A222 222 0 1 0 222 0" fill="none" stroke="#fff" stroke-opacity=".35" stroke-width="1.5" vector-effect="non-scaling-stroke"/></g>
<g class="motion" transform="rotate(-24)"><circle r="5" fill="{PINK}"><animateMotion dur="7s" repeatCount="indefinite" path="M-222 0A222 62 0 1 0 222 0"/><animate attributeName="opacity" dur="7s" repeatCount="indefinite" values="0;1;1;0" keyTimes="0;.08;.92;1"/></circle></g></g>'''
    save('hero.svg', 1000, 440, 'Nguyen Phi Cuong Manh, Software Engineer at Viettel Software', ''.join(css), defs, body,
         [(780, 200, 420, '#5b2bd6', .55), (120, 460, 380, '#0c7fae', .45), (980, 460, 300, '#c42a78', .4)])


def rating(cf):
    h = cf['history']
    X0, X1, Y0, Y1, LO, HI = 50, 780, 480, 150, 500, 2000
    X = lambda i: X0 + (X1 - X0) * i / (len(h) - 1)
    Y = lambda r: Y0 - (Y0 - Y1) * (r - LO) / (HI - LO)
    pts = [(X(i), Y(c[1])) for i, c in enumerate(h)]
    line = 'M' + 'L'.join(f'{x:.1f} {y:.1f}' for x, y in pts)
    pk = max(range(len(h)), key=lambda i: h[i][1])
    bands, stops = '', ''
    for i, (floor, name, c) in enumerate(RANKS):
        lo, hi = max(floor, LO), RANKS[i + 1][0] if i + 1 < len(RANKS) else HI
        bands += f'<rect x="{X0}" y="{Y(hi):.1f}" width="{X1 - X0}" height="{Y(lo) - Y(hi):.1f}" fill="{c}" opacity=".09"/>'
        bands += f'<path d="M{X0} {Y(lo):.1f}H{X1}" stroke="{c}" stroke-opacity=".35"/>'
        bands += BODY.text(X1 + 14, (Y(lo) + Y(hi)) / 2 + 6, name, 19, c)
        for v in (lo, hi):
            stops += f'<stop offset="{(v - LO) / (HI - LO):.4f}" stop-color="{c}"/>'
    px, py = pts[pk]
    when = date.fromtimestamp(h[pk][0]).strftime('%B %Y')
    css = '''.draw{stroke-dasharray:1;animation:draw 4s cubic-bezier(.4,0,.2,1) both}@keyframes draw{from{stroke-dashoffset:1}to{stroke-dashoffset:0}}
.late{animation:late .6s 3.4s both}@keyframes late{from{opacity:0}}.pulse{transform-box:fill-box;transform-origin:center;animation:pulse 2.4s ease-out infinite}@keyframes pulse{from{transform:scale(.6);opacity:1}to{transform:scale(3);opacity:0}}'''
    defs = f'<linearGradient id="rank" gradientUnits="userSpaceOnUse" x1="0" x2="0" y1="{Y0}" y2="{Y1}">{stops}</linearGradient>'
    stats = [(str(cf['maxRating']), 'peak rating', VIOLET), (f"{cf['solved']:,}", 'problems solved', BLUE), (str(cf['hardest']), 'hardest solved', CYAN), (str(len(h)), 'rated contests', GREEN)]
    head = ''.join(BOLD.text(50 + i * 235, 82, v, 56, c, track=-1.5) + BODY.text(52 + i * 235, 114, l, 20, MUTED) for i, (v, l, c) in enumerate(stats))
    ex, ey = pts[-1]
    body = f'''{head}{bands}
<path class="draw once" pathLength="1" d="{line}" fill="none" stroke="url(#rank)" stroke-width="3" stroke-linejoin="round"/>
<circle class="motion" r="5" fill="#fff"><animateMotion begin="4s" dur="14s" repeatCount="indefinite" path="{line}"/><animate attributeName="opacity" from="0" to="0" dur="4s"/></circle>
<g class="late once"><circle class="pulse" cx="{px:.1f}" cy="{py:.1f}" r="7" fill="none" stroke="{VIOLET}" stroke-width="2"/><circle cx="{px:.1f}" cy="{py:.1f}" r="5.5" fill="#fff"/>
{BODY.text(px + 16, py - 1, f"{h[pk][1]} in {when}", 19, INK)}<circle cx="{ex:.1f}" cy="{ey:.1f}" r="4.5" fill="#fff"/></g>
{BODY.text(X0, 514, date.fromtimestamp(h[0][0]).strftime('%b %Y'), 18, FAINT)}{BODY.text(X1, 514, f"{date.fromtimestamp(h[-1][0]).strftime('%b %Y')}, now {cf['rating']}", 18, FAINT, 'end')}'''
    save('codeforces.svg', 1000, 540, f"Codeforces rating history of {HANDLE}: peak {cf['maxRating']}", css, defs, body,
         [(200, 60, 360, '#0c6f8f', .35), (820, 120, 380, '#6a2bd6', .4)])


def stack():
    items = [('openjdk', 'Java', '#ff9a3c'), ('springboot', 'Spring Boot', '#7bd63f'), ('apachekafka', 'Kafka', '#f4f5ff'), ('redis', 'Redis', '#ff5a4d'),
             ('elasticsearch', 'Elasticsearch', '#ffd23f'), ('postgresql', 'PostgreSQL', '#6fa8ff'), ('mariadb', 'MariaDB', '#4fc3d9'), ('docker', 'Docker', '#3fa9ff'),
             ('react', 'React', '#61dafb'), ('typescript', 'TypeScript', '#5a9bff'), ('tailwindcss', 'Tailwind', '#22d3ee'), ('threedotjs', 'Three.js', '#f4f5ff'),
             ('python', 'Python', '#ffd95a'), ('fastapi', 'FastAPI', '#1fd6b0'), ('cplusplus', 'C++', '#7aa5ff'), ('cloudflare', 'Cloudflare', '#ff9447')]
    body, W, H, G = '', 111, 118, 9
    for i, (f, label, c) in enumerate(items):
        x, y = 24 + (i % 8) * (W + G), 24 + (i // 8) * (H + G)
        d = re.search(r'<path d="([^"]+)"', (HERE / 'icons' / f'{f}.svg').read_text()).group(1)
        lag = (i % 8) * .35 + (i // 8) * .5
        size = min(17, 17 * (W - 10) / BODY.width(label, 17))
        body += f'''<g transform="translate({x} {y})"><rect width="{W}" height="{H}" rx="14" fill="{c}" fill-opacity=".09" stroke="{c}" stroke-opacity=".28"/>
<rect class="lit" style="animation-delay:{lag:.2f}s" width="{W}" height="{H}" rx="14" fill="{c}" fill-opacity=".26" stroke="{c}" stroke-width="2" opacity="0"/>
<g class="hop" style="animation-delay:{lag:.2f}s"><path transform="translate({W / 2 - 23} 20) scale(1.92)" fill="{c}" d="{d}"/></g>{BODY.text(W / 2, 98, label, size, INK, 'middle')}</g>'''
    css = '.lit{animation:lit 6s ease-in-out infinite}@keyframes lit{0%,24%,100%{opacity:0}10%{opacity:1}}.hop{animation:hop 6s ease-in-out infinite}@keyframes hop{0%,24%,100%{transform:none}10%{transform:translateY(-6px)}}'
    save('stack.svg', 1000, 2 * H + G + 48, 'Tech stack: ' + ', '.join(l for _, l, _ in items), css, '', body, [(150, 0, 350, '#0c7f6e', .3), (850, 300, 380, '#7a2bd6', .35)])


def english():
    # memory decays, each review lifts it back and slows the next decay
    x, segs, dots = 560, [], []
    for i, (w, k) in enumerate([(46, 1.5), (66, 1.2), (92, .85), (190, .75)]):
        curve = [(x + w * t / 14, 70 + 130 * (1 - math.exp(-k * t / 14))) for t in range(15)]
        segs += curve
        dots.append((x, 70, i))
        x += w
    line = 'M' + 'L'.join(f'{a:.1f} {b:.1f}' for a, b in segs)
    css = '.draw{stroke-dasharray:1;animation:draw 7s linear infinite}@keyframes draw{0%{stroke-dashoffset:1}70%,100%{stroke-dashoffset:0}}'
    defs = f'<linearGradient id="l" gradientUnits="userSpaceOnUse" x1="0" x2="0" y1="70" y2="200"><stop stop-color="{GREEN}"/><stop offset=".6" stop-color="#ffd23f"/><stop offset="1" stop-color="{PINK}"/></linearGradient>'
    body = f'''{BOLD.text(44, 82, 'English Supporter', 46, INK, track=-1)}
{BODY.text(46, 126, 'Vocabulary, IELTS, TOEIC, and a review', 23, MUTED)}{BODY.text(46, 156, 'schedule fitted to how you forget.', 23, MUTED)}
{MONO.text(46, 214, 'Spring Boot  React  FastAPI  FSRS', 18, GREEN)}
<path d="M560 70H954M560 200H954" stroke="#fff" stroke-opacity=".14"/><path d="{line}" fill="none" stroke="url(#l)" stroke-opacity=".25" stroke-width="3"/>
<path class="draw once" pathLength="1" d="{line}" fill="none" stroke="url(#l)" stroke-width="4" stroke-linejoin="round"/>
{''.join(f'<circle cx="{a}" cy="{b}" r="6" fill="{GREEN}"/>' for a, b, _ in dots)}
{BODY.text(560, 48, 'remembered', 18, FAINT)}{BODY.text(954, 228, 'time', 18, FAINT, 'end')}'''
    save('english.svg', 1000, 252, 'English Supporter: a learning platform with spaced repetition', css, defs, body, [(820, 60, 340, '#0c8f5e', .4), (80, 260, 300, '#1b55c9', .35)])


def universe():
    # nine services folding into one process
    css, n = [], ''
    cols = [GREEN, CYAN, BLUE, VIOLET, PINK, '#ff9a3c', '#ffd23f', '#4fc3d9', '#7aa5ff']
    for i, c in enumerate(cols):
        a = 2 * math.pi * i / 9 - math.pi / 2
        x, y = 78 * math.cos(a), 78 * math.sin(a)
        css.append(f'.n{i}{{animation:n{i} 6s cubic-bezier(.7,0,.3,1) infinite}}@keyframes n{i}{{0%,25%,100%{{transform:translate({x:.1f}px,{y:.1f}px)}}50%,80%{{transform:none}}}}')
        n += f'<circle class="n{i}" r="11" fill="{c}"/>'
    css.append('.one{animation:one 6s infinite}@keyframes one{0%,46%,90%,100%{transform:scale(0)}54%,80%{transform:scale(1)}}')
    body = f'''{BOLD.text(32, 66, 'manhnpc.com', 38, INK, track=-1)}
{BODY.text(33, 106, 'My self-hosted corner:', 21, MUTED)}{BODY.text(33, 134, 'nine microservices', 21, MUTED)}{BODY.text(33, 162, 'folded into one.', 21, MUTED)}
{MONO.text(33, 228, 'Spring Boot  Three.js', 17, VIOLET)}
<g transform="translate(382 142)"><circle r="78" fill="none" stroke="#fff" stroke-opacity=".12" stroke-dasharray="3 6"/>{n}<circle class="one" r="34" fill="#fff"/></g>'''
    save('universe.svg', 490, 262, 'manhnpc.com: my self-hosted site', ''.join(css), '', body, [(390, 130, 220, '#7a2bd6', .5), (60, 280, 220, '#c42a78', .3)])


def cses():
    # range query [2, 6] on an 8-leaf segment tree: visited nodes, then the ones that answer it
    css = '''.v{animation:v 5s infinite}@keyframes v{0%{opacity:0}8%,75%{opacity:1}88%,100%{opacity:0}}'''
    def pos(lv, i):
        return 262 + 200 * (i + .5) / 2 ** lv, 52 + lv * 52
    edges = nodes = ''
    take, order = {(2, 1), (2, 2), (3, 6)}, []
    def visit(lv, i, lo, hi):
        if hi < 2 or lo > 6: return
        order.append((lv, i))
        if 2 <= lo and hi <= 6: return
        m = (lo + hi) // 2
        visit(lv + 1, 2 * i, lo, m); visit(lv + 1, 2 * i + 1, m + 1, hi)
    visit(0, 0, 0, 7)
    assert take <= set(order)
    for lv in range(4):
        for i in range(2 ** lv):
            x, y = pos(lv, i)
            if lv:
                a, b = pos(lv - 1, i // 2)
                edges += f'<path d="M{a:.1f} {b}L{x:.1f} {y}" stroke="#fff" stroke-opacity=".2" stroke-width="1.5"/>'
            nodes += f'<circle cx="{x:.1f}" cy="{y}" r="8.5" fill="#20243c" stroke="#fff" stroke-opacity=".35"/>'
            if (lv, i) in order:
                c = '#ffd23f' if (lv, i) in take else BLUE
                nodes += f'<circle class="v" style="animation-delay:{order.index((lv, i)) * .28:.2f}s" cx="{x:.1f}" cy="{y}" r="9.5" fill="{c}"/>'
    body = f'''{BOLD.text(32, 66, 'CSES', 38, INK, track=-1)}{BODY.text(33, 106, 'My solutions to the', 21, MUTED)}{BODY.text(33, 134, 'CSES Problem Set,', 21, MUTED)}{BODY.text(33, 162, 'in C++.', 21, MUTED)}
{MONO.text(33, 228, '224 of 400 solved', 17, '#ffd23f')}{edges}{nodes}'''
    save('cses.svg', 490, 262, 'CSES Problem Set solutions in C++', css, '', body, [(380, 100, 230, '#1b55c9', .5), (60, 280, 220, '#b8740c', .3)])


def route(food):
    """Closed walk that eats everything: nearest square first, never through the snake's own body."""
    def bfs(src, goal, wall):
        prev, q = {src: None}, deque([src])
        while q:
            u = q.popleft()
            if goal(u):
                out = []
                while u != src:
                    out.append(u)
                    u = prev[u]
                return out[::-1]
            for d in ((1, 0), (0, 1), (0, -1), (-1, 0)):
                v = u[0] + d[0], u[1] + d[1]
                if v not in prev and v not in wall and -1 <= v[0] <= 53 and -1 <= v[1] <= 7:
                    prev[v] = u
                    q.append(v)
    left, path, eaten = set(food), [(-1, -1)], {}
    while left:
        step = bfs(path[-1], left.__contains__, set(path[-14:-1])) or bfs(path[-1], left.__contains__, ())
        for c in step:
            path.append(c)
            if c in left:
                left.remove(c)
                eaten[c] = len(path) - 1
    home = lambda c: c == path[0]
    return path + (bfs(path[-1], home, set(path[-14:-1])) or bfs(path[-1], home, ())), eaten


def snake(data):
    P, S, X0, Y0, LEN = 17.6, 14, 42, 96, 18
    cells = {(x, y): lv for x, y, lv in data['cells']}
    path, eaten = route([c for c, lv in cells.items() if lv])
    n = len(path) - 1
    T = n * .12
    at = lambda c: (X0 + c[0] * P, Y0 + c[1] * P)
    pct = lambda k: f'{100 * k / n:.3f}%'
    body_kf, head_kf, angle = '', '', None
    for k, c in enumerate(path):
        x, y = at(c)
        ahead = path[k + 1] if k < n else path[1]
        want = math.degrees(math.atan2(ahead[1] - c[1], ahead[0] - c[0]))
        if angle is None:
            angle = want
        turn = (want - angle + 180) % 360 - 180
        if turn or k in (0, n):
            body_kf += f'{pct(k)}{{transform:translate({x:.1f}px,{y:.1f}px)}}'
            head_kf += f'{pct(max(k - .3, 0))}{{transform:translate({x - .3 * P * math.cos(math.radians(angle)) * (k > 0):.1f}px,{y - .3 * P * math.sin(math.radians(angle)) * (k > 0):.1f}px) rotate({angle:.0f}deg)}}'
            angle += turn
            head_kf += f'{pct(k)}{{transform:translate({x:.1f}px,{y:.1f}px) rotate({angle:.0f}deg)}}'
    css = [f'@keyframes b{{{body_kf}}}@keyframes h{{{head_kf}}}.b{{animation:b {T:.2f}s linear infinite}}.h{{animation:h {T:.2f}s linear infinite}}',
           f'.f{{transform-box:fill-box;transform-origin:center;animation:{T:.2f}s linear infinite}}',
           '.tongue{animation:tongue 1.1s steps(2) infinite}@keyframes tongue{50%{opacity:0}}']
    grid = food = ''
    for i, (c, lv) in enumerate(cells.items()):
        x, y = at(c)
        box = f'x="{x - S / 2:.1f}" y="{y - S / 2:.1f}" width="{S}" height="{S}" rx="4"'
        grid += f'<rect {box}/>'
        if lv:
            k = eaten[c]
            css.append(f'@keyframes f{i}{{0%,{pct(k - .5)}{{transform:none;opacity:1}}{pct(k + .8)}{{transform:scale(2.3) rotate(45deg);opacity:.9}}{pct(k + 2.6)},98.5%{{transform:scale(0);opacity:0}}}}')
            hue = mix(RAINBOW, (c[0] + c[1] * 1.5) / 62)
            food += f'<rect class="f" style="animation-name:f{i}" {box} fill="{mix([BG, hue], (.62, .78, .9, 1)[lv - 1])}"/>'
    # tail first so the head is drawn on top
    segs = ''.join(f'<g class="b" style="animation-delay:{-(T - i * .12 * .62):.2f}s"><circle r="{12.5 - i * .35:.1f}" fill="{c}" opacity=".22"/><circle r="{8.6 - i * .28:.1f}" fill="{c}"/></g>'
                   for i in range(LEN, 0, -1) for c in [mix(RAINBOW, i / LEN)])
    head = f'''<g class="h"><circle r="16" fill="{PINK}" opacity=".3"/><path class="tongue" d="M9 0H16M16 0L20-3M16 0L20 3" stroke="#ff4d6d" stroke-width="2" fill="none" stroke-linecap="round"/>
<rect x="-10" y="-9.5" width="21" height="19" rx="9" fill="#fff"/><circle cx="4" cy="-4.2" r="2.6" fill="{BG}"/><circle cx="4" cy="4.2" r="2.6" fill="{BG}"/></g>'''
    num = f"{data['total']:,}"
    title = BOLD.text(34, 56, num, 40, 'url(#edge)', track=-1) + BODY.text(34 + BOLD.width(num, 40, -1) + 14, 55, 'contributions in the last year', 21, MUTED)
    save('snake.svg', 1000, 242, f'A rainbow snake eating {num} contributions', ''.join(css), '',
         f'{title}<g fill="#fff" fill-opacity=".07">{grid}</g>{food}{segs}{head}', [(140, 200, 330, '#c42a78', .4), (520, 40, 340, '#1b55c9', .4), (880, 210, 330, '#0c8f5e', .4)])


def refresh_contributions():
    # the public calendar, read signed out: only what any visitor can already see
    req = urllib.request.Request(f'https://github.com/users/{HANDLE}/contributions', headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=60) as r:
        html = r.read().decode()
    days = sorted((m[1], int(m[2])) for t in re.findall(r'<td[^>]*data-date[^>]*>', html)
                  if (m := re.search(r'data-date="([\d-]+)".*data-level="(\d)"', t)))
    total = re.search(r'([\d,]+)\s+contributions?\s+in the last year', html)
    if len(days) < 360 or not total:
        raise SystemExit('GitHub changed its contribution calendar; keeping the previous drawing')
    first = date.fromisoformat(days[0][0])
    pad = first.isoweekday() % 7
    cells = [[(i + pad) // 7, (i + pad) % 7, lv] for i, (_, lv) in enumerate(days)]
    CONTRIB.write_text(json.dumps({'total': int(total[1].replace(',', '')), 'cells': cells}))


def refresh():
    def call(method, param):
        with urllib.request.urlopen(f'https://codeforces.com/api/{method}?{param}={HANDLE}', timeout=60) as r:
            return json.load(r)['result']
    user, hist = call('user.info', 'handles')[0], call('user.rating', 'handle')
    done = {s['problem']['name']: s['problem'].get('rating', 0) for s in call('user.status', 'handle') if s.get('verdict') == 'OK'}
    CF.write_text(json.dumps({'updated': date.today().isoformat(), 'rating': user['rating'], 'maxRating': user['maxRating'], 'solved': len(done),
                              'hardest': max(done.values()), 'history': [[c['ratingUpdateTimeSeconds'], c['newRating'], c['contestName']] for c in hist]}))


OUT.mkdir(exist_ok=True)
only_snake = '--snake' in sys.argv
if only_snake or '--refresh' in sys.argv:
    refresh_contributions()
if not only_snake:
    if '--refresh' in sys.argv:
        refresh()
    hero(); rating(json.loads(CF.read_text(encoding='utf-8'))); stack(); english(); universe(); cses()
snake(json.loads(CONTRIB.read_text()))
