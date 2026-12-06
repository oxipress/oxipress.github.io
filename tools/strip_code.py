"""Blanks out comments and string/char literals in Rust and Go source, keeping line breaks.

The coverage tool looks names up in code only: a WordPress function named in a doc comment or
inside a string (a hook name, an error message) is not a port of it.
"""


def strip_rust(s):
    out = []
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if s.startswith('//', i):
            j = s.find('\n', i)
            j = n if j < 0 else j
            i = j
            continue
        if s.startswith('/*', i):
            depth, i = 1, i + 2
            while i < n and depth:
                if s.startswith('/*', i):
                    depth, i = depth + 1, i + 2
                elif s.startswith('*/', i):
                    depth, i = depth - 1, i + 2
                else:
                    if s[i] == '\n':
                        out.append('\n')
                    i += 1
            continue
        # Raw strings: r"..", r#".."#, br#".."#.
        if c in 'rb' and (s.startswith('r"', i) or s.startswith('r#', i) or s.startswith('br"', i) or s.startswith('br#', i)):
            k = i + (2 if c == 'b' else 1)
            hashes = 0
            while k < n and s[k] == '#':
                hashes += 1
                k += 1
            if k < n and s[k] == '"' and (i == 0 or not (s[i - 1].isalnum() or s[i - 1] == '_')):
                end = '"' + '#' * hashes
                j = s.find(end, k + 1)
                j = n if j < 0 else j + len(end)
                out.append('""' + '\n' * s.count('\n', i, j))
                i = j
                continue
        if c == '"' or (c == 'b' and s.startswith('b"', i) and (i == 0 or not (s[i - 1].isalnum() or s[i - 1] == '_'))):
            j = i + (2 if c == 'b' else 1)
            while j < n and s[j] != '"':
                j += 2 if s[j] == '\\' else 1
            out.append('""' + '\n' * s.count('\n', i, j))
            i = j + 1
            continue
        if c == "'" or (c == 'b' and s.startswith("b'", i)):
            j = i + (2 if c == 'b' else 1)
            # A char literal closes within a few characters; a lifetime does not.
            if j < n and s[j] == '\\':
                k = s.find("'", j + 2)
                if 0 <= k - j <= 10:
                    out.append("' '")
                    i = k + 1
                    continue
            elif j + 1 < n and s[j + 1] == "'":
                out.append("' '")
                i = j + 2
                continue
            elif j + 2 < n and s[j + 2] == "'" and ord(s[j]) > 127:
                out.append("' '")
                i = j + 3
                continue
        out.append(c)
        i += 1
    return ''.join(out)


def strip_go(s):
    out = []
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if s.startswith('//', i):
            j = s.find('\n', i)
            i = n if j < 0 else j
            continue
        if s.startswith('/*', i):
            j = s.find('*/', i + 2)
            j = n if j < 0 else j + 2
            out.append('\n' * s.count('\n', i, j))
            i = j
            continue
        if c == '`':
            j = s.find('`', i + 1)
            j = n if j < 0 else j + 1
            out.append('""' + '\n' * s.count('\n', i, j))
            i = j
            continue
        if c in '"\'':
            j = i + 1
            while j < n and s[j] != c and s[j] != '\n':
                j += 2 if s[j] == '\\' else 1
            out.append(c + c)
            i = j + 1
            continue
        out.append(c)
        i += 1
    return ''.join(out)
