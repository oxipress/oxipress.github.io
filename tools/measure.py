#!/usr/bin/env python3
"""Measures how much of WordPress (PHP) the Oxipress editions cover.

Usage:
  python3 -I tools/measure.py --wp WORDPRESS_DIR [--wp-baseline OLD_WORDPRESS_DIR]
      --rust OXIPRESS_DIR --go GOPRESS_DIR [--rust-dead DEAD_TXT] > data/status.json

Method (kept deliberately simple so anyone can audit it):
- Every function and method declared in wp-includes/ and wp-admin/ (bundled
  third-party libraries excluded) is looked up in the Rust sources by name:
  a `fn name`, a call `name(`, or a path `::name`; a camelCase method also
  matches its snake_case form (wp_getPosts ~ wp_get_posts). Only code counts: comments
  and string literals are blanked first (tools/strip_code.py), so a doc
  comment or a hook name that cites a WordPress function is not a port of it.
- With --rust-dead (the stderr of `cargo check --workspace
  --message-format=short` built with RUSTFLAGS="--force-warn dead_code"), the
  Rust functions the compiler reports as never used are removed before the
  lookup: code nothing calls does not count. With --rust-target (that
  check's target directory), only the files the default build compiles are
  read: modules behind a test-only or optional-feature cfg do not count, and
  neither do #[cfg(test)] modules.
- A block's render_block_core_X()/register_block_core_X() also count when the
  Rust code registers a server renderer for core/X (Renderer::new or a
  dispatch arm). Classes count when the code declares a type of the same name
  (case and underscores ignored: WP_Query ~ WpQuery). Having a counterpart is
  not the same as behaving identically; the compatibility tests measure that.
- "Not implemented" counts the places where the Rust code deliberately
  answers 501 (`unsupported(...)`), per crate.
- With --wp-baseline, lists the PHP files that changed between the baseline
  version the Rust code follows and the target version.
- GoPress (Go) is measured the same way on code only; Go names are CamelCase,
  so the match ignores case and underscores (get_the_title ~ GetTheTitle).
"""
import argparse, collections, difflib, json, os, re, subprocess, datetime, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from strip_code import strip_go, strip_rust  # noqa: E402

SKIP = ('wp-includes/ID3/', 'wp-includes/SimplePie/', 'wp-includes/PHPMailer/', 'wp-includes/Requests/',
        'wp-includes/sodium_compat/', 'wp-includes/Text/', 'wp-includes/pomo/', 'wp-includes/php-compat/',
        'wp-includes/js/', 'wp-includes/IXR/', 'wp-includes/html-api/', 'wp-includes/interactivity-api/',
        'wp-includes/php-ai-client/third-party/', 'wp-admin/includes/class-ftp', 'wp-admin/includes/class-pclzip.php')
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


BLOCK_FILE = re.compile(r'^wp-includes/blocks/([a-z0-9-]+)\.php$')


def camel_to_snake(n):
    """wp_getPosts -> wp_get_posts, addTwoNumbers -> add_two_numbers, toJSON -> to_json."""
    n = re.sub(r'([a-z0-9])([A-Z])', r'\1_\2', n)
    n = re.sub(r'([A-Z]+)([A-Z][a-z])', r'\1_\2', n)
    return n.lower()


def coverage(wp, names, norm, renderers=frozenset(), types=None, type_norm=None, snake=None):
    """Looks every PHP function and class of WordPress up in `names` (already normalized by `norm`).
    Classes are looked up in `types` (normalized by `type_norm`) when given: the type names the code
    declares.

    A block's render_block_core_X() and register_block_core_X() also count when the code renders
    core/X under another name (`renderers`)."""
    stats = {k: [0, 0] for k, _, _ in AREAS}
    missing = {k: [] for k, _, _ in AREAS}
    classes = [0, 0]
    for rel in php_files(wp):
        s = open(os.path.join(wp, rel), encoding='utf-8', errors='replace').read()
        a = area(rel)
        for c in set(CLS.findall(s)):
            classes[0] += 1
            classes[1] += (type_norm(c) in types) if types is not None else (norm(c) in names)
        bm = BLOCK_FILE.match(rel)
        block_fns = set()
        if bm and bm.group(1) in renderers:
            slug = bm.group(1).replace('-', '_')
            block_fns = {f'render_block_core_{slug}', f'register_block_core_{slug}'}
        for n in sorted(set(FN.findall(s))):
            if n.startswith('__') or n in GENERIC: continue
            ok = norm(n) in names or n in block_fns or (snake is not None and snake(n) in names)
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


DEAD = re.compile(r'^(?P<file>[^:\n]+\.rs):(?P<line>\d+):\d+: warning: (?:(?:associated )?(?:function|functions|method|methods|items?|associated items)) (?P<names>`[^\n]*?) (?:is|are) never used')
CRATE_DONE = re.compile(r'^warning: `(?P<crate>[^`]+)` \((?P<kind>[^)]*)\) generated')


def dead_functions(path, rs, built):
    """Functions the compiler reports as never used (a `cargo check --workspace` built with
    `RUSTFLAGS="--force-warn dead_code"`, stderr in short format): {source file: {names}}.

    A file several crates compile (one pulls it in from another with #[path]) counts a function as
    dead only when every crate that compiles the file reports it."""
    if not path:
        return {}
    per_file = collections.defaultdict(lambda: collections.defaultdict(set))  # file -> crate -> names
    pending = []
    for line in open(path, encoding='utf-8', errors='replace'):
        m = DEAD.match(line)
        if m:
            f = os.path.normpath(os.path.join(rs, m.group('file')))
            pending.append((f, re.findall(r'`([A-Za-z_][A-Za-z0-9_]*)`', m.group('names'))))
            continue
        m = CRATE_DONE.match(line)
        if m:
            for f, names in pending:
                per_file[f][m.group('crate')].update(names)
            pending = []
    out = {}
    for f, by_crate in per_file.items():
        crates = (built or {}).get(f) or set(by_crate)
        names = None
        for c in crates:
            got = by_crate.get(c, set())
            names = got if names is None else names & got
        if names:
            out[f] = names
    return out


def compiled_files(target, rs):
    """The Rust source files the default build compiles, with the crates that compile each: the
    dep-info files (`<crate>-<hash>.d`) the dead-code `cargo check` leaves in its target
    directory. Modules behind a cfg the build does not enable (test-only or optional-feature code)
    are not part of the product and do not count."""
    if not target:
        return None
    out = collections.defaultdict(set)
    # target/debug/deps/<crate>-<hash>.d, or with the newer cargo layout
    # target/debug/build/<crate>/<hash>/out/<crate>-<hash>.d (also under target/<triple>/).
    dep_files = [os.path.join(r, n) for r, _, files in os.walk(target)
                 if os.path.basename(r) in ('deps', 'out') and f'{os.sep}debug{os.sep}' in r + os.sep
                 for n in files if n.endswith('.d')]
    if not dep_files:
        sys.exit(f'no deps/*.d under {target}: run the dead-code cargo check first')
    for path in dep_files:
        name = os.path.basename(path)
        crate = name.rsplit('-', 1)[0].replace('_', '-')
        first = open(path, encoding='utf-8', errors='replace').readline()
        _, _, files = first.partition(': ')
        for p in re.split(r'(?<!\\) ', files.strip()):
            p = p.replace('\\ ', ' ')
            if p.endswith('.rs'):
                out[os.path.normpath(p if os.path.isabs(p) else os.path.join(rs, p))].add(crate)
    return out


TEST_MOD = re.compile(r'#\[cfg\(test\)\]\s*(?:pub(?:\([^)]*\))?\s+)?mod\s+\w+\s*\{')


def drop_test_modules(s):
    """Blanks `#[cfg(test)] mod x { ... }` blocks in stripped Rust source."""
    while True:
        m = TEST_MOD.search(s)
        if not m:
            return s
        depth, j = 0, m.end() - 1
        while j < len(s):
            if s[j] == '{':
                depth += 1
            elif s[j] == '}':
                depth -= 1
                if depth == 0:
                    break
            j += 1
        s = s[:m.start()] + '\n' * s.count('\n', m.start(), j + 1) + s[j + 1:]


def drop_functions(s, names):
    """Blanks the definitions of `names` (signature and body) in stripped Rust source."""
    for name in names:
        for m in reversed(list(re.finditer(r'\bfn\s+' + re.escape(name) + r'\b', s))):
            i = m.start()
            depth = 0
            j = i
            while j < len(s):
                if s[j] == ';' and depth == 0:
                    break
                if s[j] == '{':
                    depth += 1
                elif s[j] == '}':
                    depth -= 1
                    if depth == 0:
                        break
                j += 1
            s = s[:i] + '\n' * s.count('\n', i, j + 1) + s[j + 1:]
    return s


def rust(wp, rs, dead_path=None, target=None):
    names, types, lines = set(), set(), 0
    unsupported = collections.Counter()
    renderers = set()
    built = compiled_files(target, rs)
    dead = dead_functions(dead_path, rs, built)
    dropped = skipped = 0
    for f in source_files(os.path.join(rs, 'crates'), '.rs'):
        raw = open(f, encoding='utf-8', errors='replace').read()
        lines += raw.count('\n')
        if built is not None and os.path.normpath(f) not in built:
            skipped += 1
            continue
        # Server-side block renderers: Renderer::new(b"core/x", ...) or a dispatch arm Some(b"core/x") =>.
        renderers.update(re.findall(r'Renderer::new\(\s*b"core/([a-z0-9-]+)"', raw))
        renderers.update(re.findall(r'Some\(b"core/([a-z0-9-]+)"\)\s*(?:\|[^=]*)?=>', raw))
        crate = os.path.relpath(f, os.path.join(rs, 'crates')).split(os.sep)[0]
        unsupported[crate] += len(re.findall(r'\bunsupported\(', raw))
        # Code only: names in comments and strings, and functions nothing calls, do not count.
        s = drop_test_modules(strip_rust(raw))
        gone = dead.get(os.path.normpath(f))
        if gone:
            s = drop_functions(s, gone)
            dropped += len(gone)
        names.update(m.lower() for m in re.findall(r'\bfn\s+([a-z_][a-z0-9_]*)', s))
        names.update(m.lower() for m in re.findall(r'([A-Za-z_][A-Za-z0-9_]*)\s*\(', s))
        names.update(m.lower() for m in re.findall(r'::([A-Za-z_][A-Za-z0-9_]*)', s))
        types.update(go_norm(m) for m in re.findall(r'\b(?:struct|enum|trait|type|union)\s+([A-Za-z_][A-Za-z0-9_]*)', s))
    out = {'commit': git_head(rs), 'lines': lines, 'wordpress': rust_wp_version(rs), 'dead_functions_dropped': dropped, 'files_not_built': skipped}
    out.update(coverage(wp, names, str.lower, renderers, types, go_norm, camel_to_snake))
    out['not_implemented'] = sorted(([c, n] for c, n in unsupported.items() if n), key=lambda x: -x[1])
    out['not_implemented_total'] = sum(unsupported.values())
    return out


def go_norm(n):
    return n.lower().replace('_', '')


def go(wp, gop):
    """Go names are CamelCase, so names are compared lowercased without underscores (get_the_title ~
    GetTheTitle). Only code counts: names in comments and strings do not. Not implemented: places
    answering 501."""
    names, types, lines, tests = set(), set(), 0, 0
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
        s = strip_go(s)
        names.update(go_norm(m) for m in re.findall(r'\bfunc\s+(?:\([^)]*\)\s*)?([A-Za-z_][A-Za-z0-9_]*)', s))
        types.update(go_norm(m) for m in re.findall(r'\btype\s+([A-Za-z_][A-Za-z0-9_]*)', s))
        names.update(go_norm(m) for m in re.findall(r'([A-Za-z_][A-Za-z0-9_]*)\s*\(', s))
    out = {'commit': git_head(gop), 'lines': lines, 'tests': tests}
    out.update(coverage(wp, names, go_norm, types=types, type_norm=go_norm))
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
    ap.add_argument('--rust-target', help='target directory of that cargo check (its deps/*.d list the files the build compiles)')
    ap.add_argument('--rust-dead', help='stderr of cargo check --workspace --message-format=short with RUSTFLAGS="--force-warn dead_code"')
    a = ap.parse_args()
    out = {
        'generated': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d %H:%M UTC'),
        'wordpress': wp_version(a.wp),
        'baseline': wp_version(a.wp_baseline) if a.wp_baseline else None,
        'delta': delta(a.wp_baseline, a.wp) if a.wp_baseline else [],
        'wp_rest_routes': wp_rest_routes(a.wp),
        'rust': rust(a.wp, a.rust, a.rust_dead, a.rust_target),
        'go': go(a.wp, a.go),
    }
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
