#!/usr/bin/env python3
"""
Genere card-dark.svg et card-light.svg : une carte sobre avec tes chiffres
GitHub (depots, contributions, PRs, etoiles) et la repartition des langages.

  - Dans GitHub Actions : GH_TOKEN fourni par le workflow. Utilise un PAT
    (secret PROFIL_PAT, scopes repo + read:user) sinon les depots prives sont
    invisibles et les chiffres sont faux.
  - En local, sans GH_TOKEN : donnees factices pour tester le rendu.

Usage : python scripts/generate_card.py [dossier_de_sortie]
"""

import datetime
import html
import json
import os
import sys
import urllib.request

LOGIN = os.environ.get("GH_LOGIN", "Chase-perfection")
TOKEN = os.environ.get("GH_TOKEN")
OUT = sys.argv[1] if len(sys.argv) > 1 else "."

FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
THEMES = {
    "dark":  {"bg": "#0d1117", "border": "#30363d", "fg": "#e6edf3", "dim": "#8b949e", "track": "#21262d"},
    "light": {"bg": "#ffffff", "border": "#d0d7de", "fg": "#1f2328", "dim": "#656d76", "track": "#eaeef2"},
}
WIDTH, PAD = 720, 28
TOP_N = 6


def graphql(query, variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {TOKEN}", "User-Agent": LOGIN},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    if "errors" in data:
        raise RuntimeError(data["errors"])
    return data["data"]["user"]


def fetch():
    # ponytail: 100 premiers depots seulement, paginer si tu en depasses 100.
    u = graphql("""
    query($login: String!) {
      user(login: $login) {
        createdAt
        pullRequests { totalCount }
        repositories(first: 100, ownerAffiliations: OWNER, isFork: false) {
          totalCount
          nodes {
            stargazerCount
            languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
              edges { size node { name color } }
            }
          }
        }
      }
    }""", {"login": LOGIN})

    langs = {}
    for repo in u["repositories"]["nodes"]:
        for e in repo["languages"]["edges"]:
            name = e["node"]["name"]
            size, color = langs.get(name, (0, e["node"]["color"] or "#8b949e"))
            langs[name] = (size + e["size"], color)

    # contributionsCollection est limite a un an : on additionne annee par annee.
    # totalContributions inclut les contributions privees si elles sont
    # activees sur le profil (ou visibles par le PAT).
    contributions = 0
    for year in range(int(u["createdAt"][:4]), datetime.date.today().year + 1):
        cc = graphql("""
        query($login: String!, $from: DateTime!, $to: DateTime!) {
          user(login: $login) {
            contributionsCollection(from: $from, to: $to) {
              contributionCalendar { totalContributions }
            }
          }
        }""", {"login": LOGIN, "from": f"{year}-01-01T00:00:00Z", "to": f"{year}-12-31T23:59:59Z"})
        contributions += cc["contributionsCollection"]["contributionCalendar"]["totalContributions"]

    stats = {
        "Dépôts": u["repositories"]["totalCount"],
        "Contributions": contributions,
        "Pull requests": u["pullRequests"]["totalCount"],
        "Étoiles": sum(n["stargazerCount"] for n in u["repositories"]["nodes"]),
    }
    return stats, langs


def mock():
    stats = {"Dépôts": 25, "Contributions": 1342, "Pull requests": 63, "Étoiles": 13}
    langs = {"JavaScript": (85400, "#f1e05a"), "PowerShell": (6100, "#012456"),
             "CSS": (4000, "#563d7c"), "HTML": (2600, "#e34c26"),
             "C#": (1100, "#178600"), "Python": (800, "#3572A5")}
    return stats, langs


def human(n):
    return f"{n/1000:.1f}k".replace(".0k", "k") if n >= 1000 else str(n)


def build_svg(stats, langs, t):
    top = sorted(langs.items(), key=lambda kv: kv[1][0], reverse=True)[:TOP_N]
    total = sum(size for _, (size, _) in top) or 1
    cols = 3
    legend_rows = (len(top) + cols - 1) // cols
    height = 196 + legend_rows * 26

    p = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" '
         f'viewBox="0 0 {WIDTH} {height}" font-family="{FONT}">',
         f'<rect x="0.5" y="0.5" width="{WIDTH-1}" height="{height-1}" rx="12" '
         f'fill="{t["bg"]}" stroke="{t["border"]}"/>']

    # Chiffres
    col_w = (WIDTH - 2 * PAD) / len(stats)
    for i, (label, value) in enumerate(stats.items()):
        x = PAD + i * col_w
        p.append(f'<text x="{x:.1f}" y="66" fill="{t["fg"]}" font-size="30" '
                 f'font-weight="600">{human(value)}</text>')
        p.append(f'<text x="{x:.1f}" y="90" fill="{t["dim"]}" font-size="13">{label}</text>')

    p.append(f'<line x1="{PAD}" y1="118" x2="{WIDTH-PAD}" y2="118" stroke="{t["border"]}"/>')

    # Barre empilee des langages
    bar_w, y = WIDTH - 2 * PAD, 140
    p.append(f'<clipPath id="bar"><rect x="{PAD}" y="{y}" width="{bar_w}" height="10" rx="5"/></clipPath>')
    p.append(f'<rect x="{PAD}" y="{y}" width="{bar_w}" height="10" rx="5" fill="{t["track"]}"/>')
    p.append('<g clip-path="url(#bar)">')
    x = PAD
    for _, (size, color) in top:
        w = bar_w * size / total
        p.append(f'<rect x="{x:.1f}" y="{y}" width="{w:.1f}" height="10" fill="{color}"/>')
        x += w
    p.append('</g>')

    # Legende
    leg_w = bar_w / cols
    for i, (name, (size, color)) in enumerate(top):
        r, c = divmod(i, cols)
        lx, ly = PAD + c * leg_w, 184 + r * 26
        p.append(f'<circle cx="{lx+5:.1f}" cy="{ly-4}" r="5" fill="{color}"/>')
        p.append(f'<text x="{lx+18:.1f}" y="{ly}" fill="{t["fg"]}" font-size="13">'
                 f'{html.escape(name)} <tspan fill="{t["dim"]}">{size/total*100:.1f}%</tspan></text>')

    p.append('</svg>')
    return "\n".join(p)


def main():
    if TOKEN:
        stats, langs = fetch()   # en CI, un echec doit faire echouer le job, pas publier de faux chiffres
    else:
        print("Pas de GH_TOKEN -> donnees factices (test local).")
        stats, langs = mock()

    os.makedirs(OUT, exist_ok=True)
    for name, theme in THEMES.items():
        path = os.path.join(OUT, f"card-{name}.svg")
        with open(path, "w", encoding="utf-8") as f:
            f.write(build_svg(stats, langs, theme))
        print(f"{path} genere.")
    assert stats and langs, "carte vide"


if __name__ == "__main__":
    main()
