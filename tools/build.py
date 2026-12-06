#!/usr/bin/env python3
"""Builds index.html from data/*.json. Usage: python3 -I tools/build.py"""
import html, json, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = lambda n: json.load(open(os.path.join(ROOT, 'data', n), encoding='utf-8'))
st, compat, bench = D('status.json'), D('compat.json'), D('bench.json')
e = html.escape
R, G = st['rust'], st['go']


def pct(a, b):
    return 100.0 * a / b if b else 0.0


def t(en, pt):
    return f'<span lang="en">{en}</span><span lang="pt">{pt}</span>'


def n(x):
    """A number in English and Brazilian formats (7,979 / 7.979)."""
    en = f'{x:,}'
    return t(en, en.replace(',', '.'))


def p(x):
    """A percentage (90.3% / 90,3%)."""
    en = f'{x:.1f}%'
    return t(en, en.replace('.', ','))


fn = R['functions']
rust_pct = pct(fn['ported'], fn['total'])
gfn = G['functions']
go_pct = pct(gfn['ported'], gfn['total'])
delta_lines = sum(d['added'] + d['removed'] for d in st['delta'])
delta_done = R.get('wordpress') == st['wordpress']

GA = {a['key']: a for a in G['areas']}


def bar(a, cls):
    v = pct(a['ported'], a['total'])
    return f'<div class="bar {cls}" role="img" aria-label="{v:.1f}%"><div class="fill" style="width:{v:.1f}%"></div></div>'


areas = ''.join(
    f'''<div class="bar-row"><div class="bar-label">{t(e(a['en']), e(a['pt']))}</div>
<div class="bars">{bar(a, 'rust')}{bar(GA[a['key']], 'go')}</div>
<div class="bar-num"><b class="c-rust">{p(pct(a['ported'], a['total']))}</b> · <b class="c-go">{p(pct(GA[a['key']]['ported'], a['total']))}</b> <small>/ {n(a['total'])}</small></div></div>'''
    for a in sorted(R['areas'], key=lambda a: -pct(a['ported'], a['total'])))

missing = ''.join(
    f'''<details><summary>{t(e(a['en']), e(a['pt']))} <small>· {len(a['missing'])}</small></summary>
<ul class="mono">{''.join(f'<li>{e(m)}</li>' for m in a['missing'])}</ul></details>'''
    for a in R['areas'] if a['missing'])

ni_max = max((n for _, n in R['not_implemented']), default=1)
not_impl = ''.join(
    f'''<div class="bar-row"><div class="bar-label mono">{e(c)}</div>
<div class="bar warn"><div class="fill" style="width:{100*n/ni_max:.1f}%"></div></div>
<div class="bar-num"><b>{n}</b></div></div>''' for c, n in R['not_implemented'][:12])

delta_rows = ''.join(
    f'<tr><td class="mono">{e(d["file"])}</td><td class="num add">+{d["added"]}</td><td class="num rem">−{d["removed"]}</td></tr>'
    for d in sorted(st['delta'], key=lambda d: -(d['added'] + d['removed'])))

def mark(v):
    return '<span class="ok">✓</span>' if v is True else ('<span class="no">✗</span>' if v is False else '<span class="na">—</span>')

compat_rows = ''.join(f'<tr><td class="mono">{e(c["url"])}</td><td>{mark(c["rust"])}</td><td>{mark(c["go"])}</td></tr>' for c in compat['cases'])
bench_rows = ''.join(
    f'<tr><td class="mono">{e(b["route"])}</td><td class="num">{n(b["rust_rps"])} <small>req/s · {b["rust_p50"]} ms</small></td><td class="num">{n(b["go_rps"])} <small>req/s · {b["go_p50"]} ms</small></td></tr>'
    for b in bench['rows'])

roadmap = [
    ('done', 'Rust: WordPress core ported (front end, admin, REST, XML-RPC, feeds)', 'Rust: núcleo do WordPress portado (front-end, painel, REST, XML-RPC, feeds)'),
    ('done', 'Rust: legacy-hash login, HTTPS-proxy canonical, PHP-serialized media metadata', 'Rust: login com hashes antigos, canonical atrás de proxy HTTPS, metadados de mídia serializados'),
    ('done' if delta_done else 'now', f'Rust: port the WordPress {st["baseline"]} → {st["wordpress"]} changes ({len(st["delta"])} files, {delta_lines} lines, mostly security fixes)', f'Rust: portar as mudanças do WordPress {st["baseline"]} → {st["wordpress"]} ({len(st["delta"])} arquivos, {delta_lines} linhas, quase todas de segurança)'),
    ('now', 'Shared compatibility suite: the same URLs against PHP, Rust and Go on every push', 'Suíte de compatibilidade comum: as mesmas URLs contra PHP, Rust e Go a cada push'),
    ('done', 'GoPress: based on Pursae (Go rewrite of WordPress), new name and logo, no outside connections by default', 'GoPress: baseado no Pursae (WordPress reescrito em Go), nome e logo novos, sem conexões externas por padrão'),
    ('now', 'GoPress: read a stock WordPress MySQL/MariaDB database (Pursae uses PostgreSQL or SQLite); prototype on the prototype/mysql-direct branch', 'GoPress: ler um banco MySQL/MariaDB comum do WordPress (o Pursae usa PostgreSQL ou SQLite); protótipo no branch prototype/mysql-direct'),
    ('next', 'GoPress: rename the wpgo module, pursae binary and PURSAE_* variables; follow WordPress 7.1.5', 'GoPress: renomear módulo wpgo, binário pursae e variáveis PURSAE_*; acompanhar o WordPress 7.1.5'),
    ('next', f'Rust: shrink the {R["not_implemented_total"]:,} "not implemented" paths, starting with REST and theme rendering', 'Rust: reduzir os ' + f'{R["not_implemented_total"]:,}'.replace(',', '.') + f' pontos "não implementado", começando por REST e renderização de temas'),
    ('next', 'Rename crates and binary from wprs to oxipress; signed releases', 'Renomear crates e binário de wprs para oxipress; releases assinadas'),
    ('next', 'Decide the main edition (Rust or Go) from compatibility, speed, memory and maintainability', 'Decidir a edição principal (Rust ou Go) por compatibilidade, velocidade, memória e manutenção'),
    ('later', 'Plugin SDK parity: users, mail, cookies and admin screens for compiled plugins', 'SDK de plugins: usuários, e-mail, cookies e telas do painel para plugins compilados'),
]
labels = {'done': ('Done', 'Feito'), 'now': ('In progress', 'Em andamento'), 'next': ('Next', 'Próximo'), 'later': ('Later', 'Depois')}
roadmap_html = ''.join(f'<li class="rm {k}"><span class="tag">{t(*labels[k])}</span>{t(e(en), e(pt))}</li>' for k, en, pt in roadmap)

page = f'''<!DOCTYPE html>
<html lang="en" data-lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Oxipress — WordPress without PHP · development status</title>
<meta name="description" content="Oxipress and GoPress rewrite WordPress {st['wordpress']} in Rust and Go. Live migration status: {rust_pct:.1f}% of WordPress functions ported to Rust.">
<meta property="og:title" content="Oxipress — WordPress without PHP">
<meta property="og:description" content="{rust_pct:.1f}% of WordPress {st['wordpress']} functions already have a Rust counterpart. See what is missing.">
<meta property="og:type" content="website">
<link rel="icon" href="favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="assets/oxipress-mark.png">
<meta property="og:image" content="https://oxipress.github.io/assets/oxipress-mark.png">
<style>
:root {{ --bg:#fbfaf8; --fg:#1c1917; --muted:#6b6560; --line:#e7e2dc; --card:#fff; --rust:#c2410c; --go:#0e7490; --ok:#15803d; --warn:#b45309; --no:#b91c1c; }}
@media (prefers-color-scheme: dark) {{ :root {{ --bg:#141210; --fg:#f2eee9; --muted:#a39b92; --line:#2e2a26; --card:#1c1916; --rust:#f97316; --go:#22d3ee; --ok:#4ade80; --warn:#fbbf24; --no:#f87171; }} }}
* {{ box-sizing:border-box }}
html {{ -webkit-text-size-adjust:100% }}
body {{ margin:0; background:var(--bg); color:var(--fg); font:16px/1.55 ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif }}
html[data-lang=en] [lang=pt], html[data-lang=pt] [lang=en] {{ display:none }}
.wrap {{ max-width:1040px; margin:0 auto; padding:0 20px }}
header {{ border-bottom:1px solid var(--line) }}
nav {{ display:flex; align-items:center; gap:18px; height:60px }}
nav .brand {{ font-weight:800; letter-spacing:-.02em; font-size:20px; margin-right:auto; color:var(--fg); text-decoration:none; display:flex; align-items:center; gap:9px }}
nav .brand img {{ width:30px; height:30px }}
.bars {{ display:grid; gap:4px }} .bar.go .fill {{ background:var(--go) }}
.c-rust {{ color:var(--rust) }} .c-go {{ color:var(--go) }}
.legend {{ display:flex; gap:18px; font-size:14px; margin:0 0 10px }} .legend i {{ display:inline-block; width:12px; height:12px; border-radius:3px; margin-right:6px; vertical-align:-1px }}
.card h3 {{ display:flex; align-items:center; gap:10px }} .card h3 img {{ width:34px; height:34px }}
.thanks {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(230px,1fr)); gap:14px }}
.thanks .card p {{ margin:6px 0 0; color:var(--muted); font-size:14px }}
nav .brand i {{ color:var(--rust); font-style:normal }}
nav a {{ color:var(--muted); text-decoration:none; font-size:14px }}
nav a:hover {{ color:var(--fg) }}
.lang button {{ border:1px solid var(--line); background:transparent; color:var(--muted); padding:3px 8px; border-radius:6px; cursor:pointer; font-size:12px }}
.lang button[aria-pressed=true] {{ color:var(--fg); border-color:var(--fg) }}
.hero {{ padding:64px 0 40px }}
.hero h1 {{ font-size:clamp(34px,6vw,56px); line-height:1.05; letter-spacing:-.035em; margin:0 0 16px; max-width:820px }}
.hero p {{ color:var(--muted); font-size:19px; max-width:700px; margin:0 }}
.pill {{ display:inline-block; font-size:13px; border:1px solid var(--line); border-radius:99px; padding:3px 10px; color:var(--muted); margin-bottom:18px }}
.stats {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(220px,1fr)); gap:14px; margin:28px 0 8px }}
.stat {{ background:var(--card); border:1px solid var(--line); border-radius:14px; padding:18px }}
.stat .k {{ font-size:13px; color:var(--muted) }}
.stat .v {{ font-size:36px; font-weight:750; letter-spacing:-.03em; margin:2px 0 }}
.stat .s {{ font-size:13px; color:var(--muted) }}
.stat.rust .v {{ color:var(--rust) }} .stat.go .v {{ color:var(--go) }}
section {{ padding:40px 0; border-top:1px solid var(--line) }}
h2 {{ font-size:26px; letter-spacing:-.02em; margin:0 0 6px }}
.lead {{ color:var(--muted); margin:0 0 22px; max-width:760px }}
.bar-row {{ display:grid; grid-template-columns:210px 1fr 150px; gap:14px; align-items:center; padding:7px 0 }}
.bar {{ height:10px; background:var(--line); border-radius:99px; overflow:hidden }}
.bar .fill {{ height:100%; background:var(--rust); border-radius:99px }}
.bar.warn .fill {{ background:var(--warn) }}
.bar-num {{ font-variant-numeric:tabular-nums; font-size:14px }} .bar-num small {{ color:var(--muted) }}
.mono {{ font-family:ui-monospace,SFMono-Regular,Menlo,monospace; font-size:13px }}
table {{ width:100%; border-collapse:collapse; font-size:14px }}
th, td {{ text-align:left; padding:9px 10px; border-bottom:1px solid var(--line); vertical-align:top }}
th {{ font-size:12px; text-transform:uppercase; letter-spacing:.05em; color:var(--muted); font-weight:600 }}
td.num {{ text-align:right; font-variant-numeric:tabular-nums; white-space:nowrap }} td.num small {{ color:var(--muted) }}
.add {{ color:var(--ok) }} .rem {{ color:var(--no) }}
.ok {{ color:var(--ok); font-weight:700 }} .no {{ color:var(--no); font-weight:700 }} .na {{ color:var(--muted) }}
.note {{ font-size:13px; color:var(--muted); margin-top:10px }}
.grid2 {{ display:grid; grid-template-columns:1fr 1fr; gap:24px }}
.card {{ background:var(--card); border:1px solid var(--line); border-radius:14px; padding:20px }}
.card h3 {{ margin:0 0 6px; font-size:18px }}
.card.rust h3 {{ color:var(--rust) }} .card.go h3 {{ color:var(--go) }}
.card ul {{ margin:8px 0 0; padding-left:18px; color:var(--muted); font-size:14px }}
details {{ border:1px solid var(--line); border-radius:10px; padding:10px 14px; margin:8px 0; background:var(--card) }}
summary {{ cursor:pointer; font-weight:600 }} summary small {{ color:var(--muted); font-weight:400 }}
details ul {{ columns:2; column-gap:28px; max-height:420px; overflow:auto; padding-left:18px; margin:12px 0 0 }}
details li {{ break-inside:avoid; color:var(--muted) }}
ol.roadmap {{ list-style:none; padding:0; margin:0 }}
.rm {{ display:flex; gap:12px; align-items:baseline; padding:10px 0; border-bottom:1px solid var(--line) }}
.rm .tag {{ flex:0 0 108px; font-size:12px; font-weight:700; text-transform:uppercase; letter-spacing:.04em }}
.rm.done .tag {{ color:var(--ok) }} .rm.now .tag {{ color:var(--rust) }} .rm.next .tag {{ color:var(--go) }} .rm.later .tag {{ color:var(--muted) }}
a {{ color:var(--rust) }}
footer {{ border-top:1px solid var(--line); padding:28px 0 48px; color:var(--muted); font-size:13px }}
@media (max-width:720px) {{ .bar-row {{ grid-template-columns:1fr; gap:4px }} .grid2 {{ grid-template-columns:1fr }} details ul {{ columns:1 }} nav a.hide {{ display:none }} }}
</style>
</head>
<body>
<header><div class="wrap"><nav>
<a class="brand" href="#"><img src="assets/oxipress-mark.svg" alt="">Oxi<i>press</i></a>
<a class="hide" href="#coverage">{t('Coverage','Cobertura')}</a>
<a class="hide" href="#compare">{t('Rust × Go','Rust × Go')}</a>
<a class="hide" href="#roadmap">{t('Roadmap','Roteiro')}</a>
<a class="hide" href="#thanks">{t('Thanks','Agradecimentos')}</a>
<a href="https://github.com/oxipress">GitHub</a>
<span class="lang"><button data-set="en">EN</button> <button data-set="pt">PT</button></span>
</nav></div></header>
<main class="wrap">
<div class="hero">
<span class="pill">{t('Target','Base')}: WordPress {e(st['wordpress'])} · {t('updated','atualizado')} {e(st['generated'])}</span>
<h1>{t('WordPress, without PHP.','WordPress, sem PHP.')}</h1>
<p>{t('Oxipress rewrites WordPress as a native server, in two editions measured against the same release: <b class="c-rust">Oxipress</b> in Rust and <b class="c-go">GoPress</b> in Go. Same admin, same URLs, no PHP. This page is generated from the code on every push.',
'O Oxipress reescreve o WordPress como servidor nativo, em duas edições medidas contra a mesma versão: <b class="c-rust">Oxipress</b> em Rust e <b class="c-go">GoPress</b> em Go. Mesmo painel, mesmas URLs, sem PHP. Esta página é gerada a partir do código a cada push.')}</p>
<div class="stats">
<div class="stat rust"><div class="k">{t('Rust edition · WordPress functions ported','Edição Rust · funções do WordPress portadas')}</div><div class="v">{p(rust_pct)}</div><div class="s">{n(fn['ported'])} / {n(fn['total'])} · {n(R['lines'])} {t('lines of Rust','linhas de Rust')}</div></div>
<div class="stat"><div class="k">{t('Still answering 501','Ainda respondem 501')}</div><div class="v">{n(R['not_implemented_total'])}</div><div class="s">{t('code paths in the Rust edition','pontos no código da edição Rust')}</div></div>
<div class="stat"><div class="k">{t(f'WordPress {st["baseline"]} → {st["wordpress"]} ported', f'WordPress {st["baseline"]} → {st["wordpress"]} portado') if delta_done else t(f'WordPress {st["baseline"]} → {st["wordpress"]} to port', f'WordPress {st["baseline"]} → {st["wordpress"]} a portar')}</div><div class="v">{'✓ ' if delta_done else ''}{len(st['delta'])}</div><div class="s">{t('PHP files','arquivos PHP')} · {delta_lines} {t('lines changed','linhas alteradas')}</div></div>
<div class="stat go"><div class="k">{t('GoPress · WordPress functions matched','GoPress · funções do WordPress com equivalente')}</div><div class="v">{p(go_pct)}</div><div class="s">{n(gfn['ported'])} / {n(gfn['total'])} · {n(G['lines'])} {t('lines of Go','linhas de Go')}</div></div>
</div>
</div>

<section id="coverage">
<h2>{t('Coverage by area','Cobertura por área')}</h2>
<p class="lead">{t(f'Share of the functions and methods declared in WordPress {st["wordpress"]} (wp-includes and wp-admin, bundled third-party libraries excluded) that have a counterpart in each edition. Only code counts: a name in a comment or a string does not, nor a Rust function the compiler reports as never called. A counterpart is not proof of identical behavior — the compatibility suite below measures that. GoPress is a rewrite rather than a function-by-function port, so name matching (case and underscores ignored) understates it.',
f'Parte das funções e métodos declarados no WordPress {st["wordpress"]} (wp-includes e wp-admin, sem bibliotecas de terceiros) que têm equivalente em cada edição. Só conta código: um nome em comentário ou string não conta, nem uma função Rust que o compilador aponta como nunca chamada. Ter equivalente não prova comportamento idêntico — a suíte de compatibilidade abaixo mede isso. O GoPress é uma reescrita e não um port função a função, então a busca por nome (sem diferenciar maiúsculas e sublinhados) subestima o que ele já faz.')}</p>
<div class="legend"><span><i style="background:var(--rust)"></i>Oxipress (Rust)</span><span><i style="background:var(--go)"></i>GoPress (Go)</span></div>
{areas}
<p class="note">{t('Classes','Classes')}: Rust {R['classes']['ported']} / {R['classes']['total']} · Go {G['classes']['ported']} / {G['classes']['total']} · oxipress <span class="mono">{e(R['commit'])}</span> · gopress <span class="mono">{e(G['commit'])}</span></p>
</section>

<section id="missing">
<h2>{t('What is missing','O que falta')}</h2>
<p class="lead">{t('WordPress functions with no Rust counterpart yet, by area. Open an area to see the list; each item is a good first issue.','Funções do WordPress ainda sem equivalente em Rust, por área. Abra uma área para ver a lista; cada item é uma boa primeira contribuição.')}</p>
{missing}
<h3 style="margin-top:28px">{t('"Not implemented" paths by crate','Pontos "não implementado" por crate')}</h3>
<p class="lead">{t('Places where the Rust code knowingly answers 501 instead of guessing (for example a filter callback it cannot run yet).','Lugares onde o código Rust responde 501 de propósito em vez de adivinhar (por exemplo um callback de filtro que ainda não sabe executar).')}</p>
{not_impl}
<h3 style="margin-top:28px">{t(f'Changes from WordPress {st["baseline"]} to {st["wordpress"]}', f'Mudanças do WordPress {st["baseline"]} para {st["wordpress"]}')}</h3>
<p class="lead">{t('These PHP changes are ported to the Rust edition (mostly security fixes, each with its test).','Estas mudanças em PHP já estão portadas na edição Rust (quase todas de segurança, cada uma com teste).') if delta_done else t('The Rust code follows the previous release; these PHP changes still have to be ported.','O código Rust segue a versão anterior; estas mudanças em PHP ainda precisam ser portadas.')}</p>
<table><thead><tr><th>{t('File','Arquivo')}</th><th class="num">+</th><th class="num">−</th></tr></thead><tbody>{delta_rows}</tbody></table>
</section>

<section id="compare">
<h2>Rust × Go</h2>
<p class="lead">{t('Both editions run against the same database and must return byte-for-byte what WordPress (PHP) returns, or 501. The better one — compatibility, speed, memory, maintainability — becomes the main edition.','As duas edições rodam no mesmo banco e precisam devolver byte a byte o que o WordPress (PHP) devolve, ou 501. A melhor — em compatibilidade, velocidade, memória e manutenção — vira a edição principal.')}</p>
<div class="grid2">
<div class="card rust"><h3><img src="assets/oxipress-mark.svg" alt="">Oxipress · <a href="https://github.com/oxipress/oxipress">oxipress</a></h3>
<ul><li>{t('Full core: front end, admin, block editor, REST, XML-RPC','Núcleo completo: front-end, painel, editor de blocos, REST, XML-RPC')}</li><li>{t('Started from WPRS (GPL), developed independently','Partiu do WPRS (GPL), desenvolvido de forma independente')}</li><li>{t('PCRE-compatible regex engine for WordPress formatting','Motor de regex compatível com PCRE para a formatação do WordPress')}</li></ul></div>
<div class="card go"><h3><img src="assets/gopress-mark.svg" alt="">GoPress · <a href="https://github.com/oxipress/gopress">gopress</a></h3>
<ul><li>{t('Based on Pursae, a full Go rewrite of WordPress: admin, editor, 18 built-in plugins, WebAssembly plugins','Baseado no Pursae, uma reescrita completa do WordPress em Go: painel, editor, 18 plugins embutidos, plugins em WebAssembly')}</li><li>{t('PostgreSQL or SQLite; a MySQL-direct prototype (PHP-exact json_encode, permalinks) is on its own branch','PostgreSQL ou SQLite; um protótipo que lê o MySQL direto (json_encode idêntico ao PHP, permalinks) fica num branch próprio')}</li><li>{t("Small binary and memory; hard part: Go's regexp has no lookbehind, used in WordPress formatting",'Binário e memória pequenos; parte difícil: o regexp do Go não tem lookbehind, usado na formatação do WordPress')}</li></ul></div>
</div>
<h3 style="margin-top:28px">{t('Compatibility','Compatibilidade')}</h3>
<p class="lead">{t('The Go column is the GoPress MySQL-direct prototype, which reads the same database as the Rust edition.','A coluna Go é o protótipo do GoPress que lê o MySQL direto, no mesmo banco da edição Rust.')}</p>
<table><thead><tr><th>{t('Request','Requisição')}</th><th>Rust</th><th>Go</th></tr></thead><tbody>{compat_rows}</tbody></table>
<p class="note">{t(e(compat['note_en']), e(compat['note_pt']))}</p>
<h3 style="margin-top:28px">{t('Speed (preliminary)','Velocidade (preliminar)')}</h3>
<table><thead><tr><th>{t('Route','Rota')}</th><th class="num">Rust</th><th class="num">Go</th></tr></thead><tbody>{bench_rows}
<tr><td>{t('Memory (resident)','Memória (residente)')}</td><td class="num">{bench['memory']['rust_mb']} MB</td><td class="num">{bench['memory']['go_mb']} MB</td></tr>
<tr><td>{t('Binary size','Tamanho do binário')}</td><td class="num">{bench['binary']['rust_mb']} MB</td><td class="num">{bench['binary']['go_mb']} MB</td></tr></tbody></table>
<p class="note">{e(bench['machine'])}. {t(e(bench['caveat_en']), e(bench['caveat_pt']))}</p>
</section>

<section id="roadmap">
<h2>{t('Roadmap','Roteiro')}</h2>
<ol class="roadmap">{roadmap_html}</ol>
</section>

<section id="thanks">
<h2>{t('Thanks','Agradecimentos')}</h2>
<p class="lead">{t('Oxipress stands on work other people did first and shared. Thank you.','O Oxipress se apoia em trabalho que outras pessoas fizeram antes e compartilharam. Obrigado.')}</p>
<div class="thanks">
<div class="card"><h3><a href="https://wordpress.org/">WordPress</a></h3><p>{t('Every behavior here follows WordPress and its contributors: the code, the admin, the block editor and the docs.','Todo comportamento aqui segue o WordPress e seus colaboradores: o código, o painel, o editor de blocos e a documentação.')}</p></div>
<div class="card"><h3><a href="https://github.com/cullenwebber/wprs">WPRS</a></h3><p>{t('By Cullen Webber. The Rust rewrite the Oxipress edition starts from.','De Cullen Webber. A reescrita em Rust de onde parte a edição Oxipress.')}</p></div>
<div class="card"><h3><a href="https://github.com/pursae/pursae">Pursae</a></h3><p>{t('By Bora Ata Türkoğlu, Aleyna Özyaman and Davut İlbak. The Go rewrite GoPress is built on.','De Bora Ata Türkoğlu, Aleyna Özyaman e Davut İlbak. A reescrita em Go sobre a qual o GoPress é feito.')}</p></div>
<div class="card"><h3>{t('Inspiration','Inspiração')}</h3><p>{t('Projects that showed WordPress and Go could meet:','Projetos que mostraram que WordPress e Go podiam se encontrar:')} <a href="https://github.com/0xmattg/go-press">0xmattg/go-press</a>, <a href="https://github.com/jasonknight/gopress">jasonknight/gopress</a>, <a href="https://github.com/sogko/go-wordpress">sogko/go-wordpress</a>.</p></div>
</div>
</section>

<section id="contribute">
<h2>{t('Contribute','Contribua')}</h2>
<p class="lead">{t('Pick a function from "What is missing", port it with a test that compares against WordPress, and open a pull request. Discussions and issues are open on GitHub.','Escolha uma função em "O que falta", porte com um teste que compare com o WordPress e abra um pull request. Discussões e issues estão abertas no GitHub.')}</p>
<p><a href="https://github.com/oxipress/oxipress">oxipress</a> · <a href="https://github.com/oxipress/gopress">gopress</a> · <a href="https://github.com/oxipress/oxipress.github.io">{t('this page and the measuring tools','esta página e as ferramentas de medição')}</a></p>
</section>
</main>
<footer><div class="wrap">
{t('Oxipress and GoPress are free software (GPL-2.0-or-later), built on WPRS by Cullen Webber and Pursae by Bora Ata Türkoğlu, Aleyna Özyaman and Davut İlbak, and port the behavior of WordPress. Not affiliated with WordPress, the WordPress Foundation or Automattic. "WordPress" is a trademark of the WordPress Foundation.',
'Oxipress e GoPress são software livre (GPL-2.0-or-later), feitos sobre o WPRS, de Cullen Webber, e o Pursae, de Bora Ata Türkoğlu, Aleyna Özyaman e Davut İlbak, e portam o comportamento do WordPress. Sem vínculo com o WordPress, a WordPress Foundation ou a Automattic. "WordPress" é marca da WordPress Foundation.')}
</div></footer>
<script>
(function () {{
  var saved = localStorage.getItem('oxipress-lang');
  var lang = saved || ((navigator.language || 'en').toLowerCase().startsWith('pt') ? 'pt' : 'en');
  function set(l) {{
    document.documentElement.dataset.lang = l; document.documentElement.lang = l === 'pt' ? 'pt-BR' : 'en';
    document.querySelectorAll('.lang button').forEach(function (b) {{ b.setAttribute('aria-pressed', b.dataset.set === l); }});
  }}
  document.querySelectorAll('.lang button').forEach(function (b) {{ b.addEventListener('click', function () {{ localStorage.setItem('oxipress-lang', b.dataset.set); set(b.dataset.set); }}); }});
  set(lang);
}})();
</script>
</body>
</html>
'''
open(os.path.join(ROOT, 'index.html'), 'w', encoding='utf-8').write(page)
print('index.html', len(page))
