#!/usr/bin/env python3
"""Measures how much of WordPress (PHP) the Oxipress editions cover.

Usage:
  python3 -I tools/measure.py --wp WORDPRESS_DIR [--wp-baseline OLD_WORDPRESS_DIR]
      --rust OXIPRESS_DIR --go GOPRESS_DIR > data/status.json

Method (kept deliberately simple so anyone can audit it):
- Every function and method declared in wp-includes/ and wp-admin/ (bundled
  third-party libraries excluded) is looked up in the Rust sources by name:
  a `fn name`, a call `name(`, or a path `::name`. Having a counterpart is not
  the same as behaving identically; the compatibility tests measure that.
- "Not implemented" counts the places where the Rust code deliberately
  answers 501 (`unsupported(...)`), per crate.
- With --wp-baseline, lists the PHP files that changed between the baseline
  version the Rust code follows and the target version.
- GoPress (Go) is measured the same way; Go names are CamelCase, so the match
  ignores case and underscores (get_the_title ~ GetTheTitle), and snake_case
  WordPress names cited in the Go code also count.
"""
import argparse, collections, difflib, json, os, re, subprocess, datetime

SKIP = ('wp-includes/ID3/', 'wp-includes/SimplePie/', 'wp-includes/PHPMailer/', 'wp-includes/Requests/',
        'wp-includes/sodium_compat/', 'wp-includes/Text/', 'wp-includes/pomo/', 'wp-includes/php-compat/',
        'wp-includes/js/', 'wp-includes/IXR/', 'wp-includes/html-api/', 'wp-includes/interactivity-api/')
FN = re.compile(r'^\s*(?:(?:public|private|protected|static|final|abstract)\s+)*function\s+&?\s*([A-Za-z_][A-Za-z0-9_]*)\s*\(', re.M)
CLS = re.compile(r'^\s*(?:final\s+|abstract\s+)*(?:class|trait|interface)\s+([A-Za-z_][A-Za-z0-9_]*)', re.M)
GENERIC = {'get', 'set', 'run', 'init', 'render', 'prepare_items'}

AREAS = [  # (key, English, Portuguese)
    ('admin', 'Admin (wp-admin)', 'Painel (wp-admin)'),
    ('rest', 'REST API', 'REST API'),
    ('blocks', 'Blocks & editor', 'Blocos e editor'),
    ('xmlrpc', 'XML-RPC', 'XML-RPC'),
    ('data', 'Content & data', 'Conteúdo e dados'),
    ('front', 'Front end & core', 'Front-end e núcleo'),
    ('other', 'Other core', 'Outros do núcleo'),
]


def area(p):
    if p.startswith('wp-admin/'): return 'admin'
    if 'rest-api' in p: return 'rest'
    b = os.path.basename(p)
    if 'blocks' in p or 'block' in b or 'global-styles' in p or 'theme-json' in p or 'fonts' in p or 'style-engine' in p: return 'blocks'
    if 'xmlrpc' in p: return 'xmlrpc'
    if re.search(r'(query|post|meta|taxonomy|comment|user|option|wpdb|cache|revision|capabilit|role|session)', p): return 'data'
    if re.search(r'(template|theme|formatting|kses|shortcode|embed|media|link-template|nav-menu|widget|script|style|l10n|feed|rss|sitemap|canonical|rewrite|class-wp\.php|http|cron|mail|pluggable|load|default)', p): return 'front'
    return 'other'


def php_files(wp):
    for root, _, files in os.walk(wp):
        for f in files:
            if not f.endswith('.php'): continue
            rel = os.path.relpath(os.path.join(root, f), wp)
            if rel.startswith(SKIP) or not rel.startswith(('wp-includes/', 'wp-admin/')): continue
            yield rel


def source_files(root, ext):
    for r, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in ('target', '.git', 'node_modules')]
        for f in files:
            if f.endswith(ext): yield os.path.join(r, f)


def wp_version(wp):
    m = re.search(r"\$wp_version\s*=\s*'([^']+)'", open(os.path.join(wp, 'wp-includes/version.php')).read())
    return m.group(1) if m else '?'


def git_head(path):
    try:
        return subprocess.run(['git', '-C', path, 'rev-parse', '--short', 'HEAD'], capture_output=True, text=True).stdout.strip()
    except Exception:
        return ''


def coverage(wp, names, norm):
    """Looks every PHP function and class of WordPress up in `names` (already normalized by `norm`)."""
    stats = {k: [0, 0] for k, _, _ in AREAS}
    missing = {k: [] for k, _, _ in AREAS}
    classes = [0, 0]
    for rel in php_files(wp):
        s = open(os.path.join(wp, rel), encoding='utf-8', errors='replace').read()
        a = area(rel)
        for c in set(CLS.findall(s)):
            classes[0] += 1
            classes[1] += norm(c) in names
        for n in sorted(set(FN.findall(s))):
            if n.startswith('__') or n in GENERIC: continue
            ok = norm(n) in names
            stats[a][0] += 1
            stats[a][1] += ok
            if not ok: missing[a].append(f'{rel}::{n}')
    total = [sum(v[0] for v in stats.values()), sum(v[1] for v in stats.values())]
    return {
        'functions': {'total': total[0], 'ported': total[1]},
        'classes': {'total': classes[0], 'ported': classes[1]},
        'areas': [{'key': k, 'en': en, 'pt': pt, 'total': stats[k][0], 'ported': stats[k][1], 'missing': missing[k]} for k, en, pt in AREAS],
    }


def rust_wp_version(rs):
    """The WordPress version the Rust code follows: its WP_VERSION constant."""
    try:
        s = open(os.path.join(rs, 'crates/wprs-admin/src/update.rs'), encoding='utf-8').read()
    except OSError:
        return None
    m = re.search(r'pub const WP_VERSION: &str = "([^"]+)"', s)
    return m.group(1) if m else None


def rust(wp, rs):
    names, lines = set(), 0
    unsupported = collections.Counter()
    for f in source_files(os.path.join(rs, 'crates'), '.rs'):
        s = open(f, encoding='utf-8', errors='replace').read()
        lines += s.count('\n')
        crate = os.path.relpath(f, os.path.join(rs, 'crates')).split(os.sep)[0]
        unsupported[crate] += len(re.findall(r'\bunsupported\(', s))
        names.update(m.lower() for m in re.findall(r'\bfn\s+([a-z_][a-z0-9_]*)', s))
        names.update(m.lower() for m in re.findall(r'([A-Za-z_][A-Za-z0-9_]*)\s*\(', s))
        names.update(m.lower() for m in re.findall(r'::([A-Za-z_][A-Za-z0-9_]*)', s))
        names.update(m.lower() for m in re.findall(r'\b(WP_[A-Za-z_]+|[A-Z][A-Za-z]+_[A-Za-z_]+)\b', s))
    out = {'commit': git_head(rs), 'lines': lines, 'wordpress': rust_wp_version(rs)}
    out.update(coverage(wp, names, str.lower))
    out['not_implemented'] = sorted(([c, n] for c, n in unsupported.items() if n), key=lambda x: -x[1])
    out['not_implemented_total'] = sum(unsupported.values())
    return out


def go_norm(n):
    return n.lower().replace('_', '')


def go(wp, gop):
    """Go names are CamelCase, so names are compared lowercased without underscores (get_the_title ~
    GetTheTitle). Comments that name a WordPress function in snake_case also count, as the Go code
    documents its PHP counterpart that way. Not implemented: places answering 501."""
    names, lines, tests = set(), 0, 0
    unsupported = collections.Counter()
    for f in source_files(gop, '.go'):
        s = open(f, encoding='utf-8', errors='replace').read()
        lines += s.count('\n')
        if f.endswith('_test.go'):
            tests += len(re.findall(r'^func Test', s, re.M))
            continue
        pkg = os.path.relpath(f, gop).split(os.sep)
        pkg = pkg[1] if pkg[0] in ('internal', 'cmd', 'pkg') and len(pkg) > 2 else pkg[0]
        unsupported[pkg] += len(re.findall(r'StatusNotImplemented|\b501\b', s))
        names.update(go_norm(m) for m in re.findall(r'\bfunc\s+(?:\([^)]*\)\s*)?([A-Za-z_][A-Za-z0-9_]*)', s))
        names.update(go_norm(m) for m in re.findall(r'\btype\s+([A-Za-z_][A-Za-z0-9_]*)', s))
        names.update(go_norm(m) for m in re.findall(r'\b([a-z][a-z0-9]*(?:_[a-z0-9]+)+)\b', s))
        names.update(go_norm(m) for m in re.findall(r'\b(WP_[A-Za-z_]+)\b', s))
    out = {'commit': git_head(gop), 'lines': lines, 'tests': tests}
    out.update(coverage(wp, names, go_norm))
    out['not_implemented'] = sorted(([c, n] for c, n in unsupported.items() if n), key=lambda x: -x[1])
    out['not_implemented_total'] = sum(unsupported.values())
    return out


def delta(old, new):
    out = []
    for rel in sorted(set(php_files(new)) | set(php_files(old))):
        a = os.path.join(old, rel)
        b = os.path.join(new, rel)
        sa = open(a, encoding='utf-8', errors='replace').read().splitlines() if os.path.exists(a) else []
        sb = open(b, encoding='utf-8', errors='replace').read().splitlines() if os.path.exists(b) else []
        if sa == sb: continue
        add = rem = 0
        for l in difflib.unified_diff(sa, sb, lineterm='', n=0):
            if l.startswith('+') and not l.startswith('+++'): add += 1
            elif l.startswith('-') and not l.startswith('---'): rem += 1
        out.append({'file': rel, 'added': add, 'removed': rem})
    return out


def wp_rest_routes(wp):
    n = 0
    for rel in php_files(wp):
        n += open(os.path.join(wp, rel), encoding='utf-8', errors='replace').read().count('register_rest_route(')
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--wp', required=True)
    ap.add_argument('--wp-baseline')
    ap.add_argument('--rust', required=True)
    ap.add_argument('--go', required=True)
    a = ap.parse_args()
    out = {
        'generated': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d %H:%M UTC'),
        'wordpress': wp_version(a.wp),
        'baseline': wp_version(a.wp_baseline) if a.wp_baseline else None,
        'delta': delta(a.wp_baseline, a.wp) if a.wp_baseline else [],
        'wp_rest_routes': wp_rest_routes(a.wp),
        'rust': rust(a.wp, a.rust),
        'go': go(a.wp, a.go),
    }
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
