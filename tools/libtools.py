"""Developer tools for the OSTW library (the OSTW game kits repository reuses them from tools/kittools.py).
    python3 tools/libtools.py harness <out.ostw>     writes a test mode that calls every macro and method (compile it with tools/compile.sh)
    python3 tools/libtools.py check <compiled.txt>   nested array functions (Overwatch rejects them) and the biggest rules
    python3 tools/libtools.py readme                 rewrites README.md: the count line and one section per module
    python3 tools/libtools.py structs                checks that each single struct's fields, Slot(...) and ...Field numbers agree
    python3 tools/libtools.py coverage               lists the macros, methods and constants no example uses
"""
import html, os, re, sys
LIB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_FILES = {'compression/base100_overpy_original.ostw', 'compression/mappedarray.ostw', 'projectiles/projectiles.ostw'}
DECL_START = re.compile(r'^(void|[A-Z][A-Za-z]*(?:\[\])?)\s+([A-Z][A-Za-z0-9_]*)\(', re.M)
ARRAY_FUNCS = ['FilteredArray', 'SortedArray', 'MappedArray', 'IsTrueForAny', 'IsTrueForAll']
DUMMY = {
    'Number': '2', 'Boolean': 'true', 'Vector': 'Vector(1, 2, 3)', 'Player': 'EventPlayer()', 'Player[]': 'AllPlayers(Team.All)',
    'Vector[]': '[Vector(0, 0, 0), Vector(4, 0, 0), Vector(4, 0, 4)]', 'Number[]': '[0, 4, 8]', 'String': '"text"', 'String[]': '["ab", "cd"]',
    'Hero': 'Hero.Ana', 'Hero[]': '[Hero.Ana, Hero.Mercy]', 'Team': 'Team.Team1', 'Color': 'Color.Red', 'Button': 'Button.Interact',
    'Location': 'Location.Left', 'Icon': 'Icon.Flag', 'Any': '1', 'Any[]': '[1, 2, 3]', 'ProjectileType': 'ProjectileType.PharahRocket',
    'Communication': 'Communication.Hello', 'Boolean[]': '[true, false]', 'Map': 'Map.Hanamura', 'Effect': 'Effect.Sphere',
}


def split_params(text, start):
    """text[start] is just after '(' -> (list of parameter texts, index of the closing paren)."""
    depth, i, begin, params = 0, start, start, []
    while i < len(text):
        c = text[i]
        if c == '"':
            i = text.index('"', i + 1) + 1
            continue
        if c in '([':
            depth += 1
        elif c in ')]':
            if depth == 0:
                params.append(text[begin:i])
                return params, i
            depth -= 1
        elif c == ',' and depth == 0:
            params.append(text[begin:i])
            begin = i + 1
        i += 1
    raise ValueError('unbalanced')


def entry_categories(entry):
    """[(category, [module paths])] from an entry file's "// ---------- Name ----------" comments and imports, in order.
    Paths are relative to this library's folder (another repository's entry file gives paths like "../OSTW game kits/tag").
    An import of this library's own library.ostw (the game kits import it) is left out."""
    text = open(os.path.join(LIB, entry), encoding='utf-8').read()
    base = os.path.dirname(entry)
    groups = []
    for line in text.split('\n'):
        c = re.match(r'^// -{5,} (.+?) -{5,}$', line)
        if c:
            groups.append((c.group(1), []))
        m = re.match(r'^import "([^"]+)\.ostw";', line)
        if m:
            module = os.path.normpath(os.path.join(base, m.group(1))).replace(os.sep, '/')
            if os.path.abspath(os.path.join(LIB, module)) != os.path.join(LIB, 'library') and groups:
                groups[-1][1].append(module)
    return groups


# modules with rules and variables of their own, imported separately: (README heading, module path)
SEPARATE = [('Pathfinding (import it separately)', 'pathfinding/pathfinding')]


def library_modules():
    """The general library's module paths in library.ostw order, then the separately imported ones."""
    return [m for _, members in entry_categories('library.ostw') for m in members] + [m for _, m in SEPARATE]





def module_info(module):
    """(banner lines, [entries]) for one module; entry = dict(kind, name, params, head, comment, body)."""
    text = open(os.path.join(LIB, module + '.ostw'), encoding='utf-8').read()
    banner = []
    m = re.search(r'^// ={10,}\n(.*?)^// ={10,}', text, re.S | re.M)
    if m:
        banner = [line[2:] if line.startswith('//') else line for line in m.group(1).rstrip('\n').split('\n')]
    entries = []
    for d in DECL_START.finditer(text):
        params_text, close = split_params(text, d.end())
        after = text[close + 1:close + 60].lstrip()
        if not (after.startswith(':') or after.startswith('{') or after.startswith('"')):
            continue
        before = text[:d.start()].rstrip('\n').split('\n')
        comment = []
        while before and before[-1].strip().startswith('//') and not before[-1].strip().startswith('// ---') and not before[-1].strip().startswith('// ==='):
            comment.insert(0, before.pop().strip()[2:].strip())
        params = []
        for p in [p.strip() for p in params_text if p.strip()]:
            default = None
            if '=' in p:
                p, default = p.split('=', 1)
                p, default = p.strip(), default.strip()
            words = p.split()
            mode = words[0] if words[0] in ('in', 'ref') else ''
            params.append((mode, ' '.join(words[1:-1]) if mode else ' '.join(words[:-1]), words[-1], default))
        # body: up to the end of the macro expression (';' at depth 0) or the method's closing brace
        if after.startswith(':'):
            body_start = text.index(':', close) + 1
            depth, i = 0, body_start
            while i < len(text):
                c = text[i]
                if c == '"':
                    i = text.index('"', i + 1) + 1
                    continue
                if c in '([{':
                    depth += 1
                elif c in ')]}':
                    depth -= 1
                elif c == ';' and depth == 0:
                    break
                i += 1
            body = text[body_start:i]
        else:
            brace = text.index('{', close)
            depth, i = 0, brace
            while i < len(text):
                if text[i] == '{':
                    depth += 1
                elif text[i] == '}':
                    depth -= 1
                    if depth == 0:
                        break
                i += 1
            body = text[brace:i + 1]
        head = re.sub(r'\s+', ' ', text[d.end() - len(d.group(2)) - 1:close + 1]).strip()
        head = head[head.index(d.group(2)):]
        entries.append(dict(kind=d.group(1), name=d.group(2), params=params, head=head, comment=' '.join(comment), body=body))
    return banner, entries


def constants(module):
    """Number constants like `Number HalfNote: 2;` -> [(name, value)]."""
    text = open(os.path.join(LIB, module + '.ostw'), encoding='utf-8').read()
    return re.findall(r'^Number ([A-Z][A-Za-z0-9]*): ([^;\n]+);', text, re.M)


def md(text):
    """Escapes what the old README escaped: | and <."""
    return text.replace('|', '&#124;').replace('<', '&lt;')


def all_entries(modules=None):
    out = []
    for module in (modules if modules is not None else library_modules()):
        for e in module_info(module)[1]:
            e['module'] = module
            out.append(e)
    return out


# ---------- harness ----------

def harness(out_path, per_routine=25, entries=None, imports=None):
    """A test mode calling every macro and method in entries (default: the whole library and the separate modules)."""
    entries = entries if entries is not None else all_entries()
    imports = imports if imports is not None else [f'{LIB}/library.ostw'] + [f'{LIB}/{m}.ostw' for _, m in SEPARATE]
    lines = [f'import "{i}";' for i in imports] + ['globalvar define testValue;']
    refs = 0
    calls = []
    for e in entries:
        args = []
        for mode, ptype, name, default in e['params']:
            if mode == 'ref':
                args.append(f'refTest{refs}')
                refs += 1
            else:
                args.append(DUMMY.get(ptype, '1'))
        call = f'{e["name"]}({", ".join(args)})'
        calls.append(f'    {call};' if e['kind'] == 'void' else f'    testValue = {call};')
    lines += [f'globalvar define refTest{k};' for k in range(refs)]
    # subroutines: event-specific values like EventDamage() are only warnings there
    for k in range(0, len(calls), per_routine):
        lines += [f'void Test{k // per_routine}() "Test {k // per_routine}"', '{'] + calls[k:k + per_routine] + ['}']
    lines += ['rule: "Run every test"', 'Event.OngoingPlayer', '{'] + [f'    Test{k}();' for k in range((len(calls) + per_routine - 1) // per_routine)] + ['}']
    open(out_path, 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
    print(f'{len(entries)} declarations, {refs} ref variables -> {out_path}')


# ---------- checking compiled workshop code ----------

WS_ARRAY_FUNCS = ['Filtered Array(', 'Sorted Array(', 'Mapped Array(', 'Is True For Any(', 'Is True For All(']


def ws_args(text, start):
    """text[start] is just after '(' -> list of (arg start, arg end)."""
    depth, i, begin, spans = 0, start, start, []
    while i < len(text):
        c = text[i]
        if c == '"':
            j = i + 1
            while text[j] != '"':
                j += 2 if text[j] == '\\' else 1
            i = j + 1
            continue
        if c == '(':
            depth += 1
        elif c == ')':
            if depth == 0:
                spans.append((begin, i))
                return spans
            depth -= 1
        elif c == ',' and depth == 0:
            spans.append((begin, i))
            begin = i + 1
        i += 1
    return spans


def stats(path):
    """What's in compiled workshop code: nested array functions (the conditions they're in), the rules biggest first as
    (KB, name), and the element count."""
    text = open(path, encoding='utf-8').read()
    nested = []
    for f in WS_ARRAY_FUNCS:
        for m in re.finditer(re.escape(f), text):
            spans = ws_args(text, m.end())
            if len(spans) >= 2:
                condition = text[spans[1][0]:spans[1][1]]
                if any(g in condition for g in WS_ARRAY_FUNCS):
                    nested.append(condition[:160].strip())
    sizes = sorted(((len(m.group(0).encode('utf-8')) / 1024, m.group(1))
                    for m in re.finditer(r'^rule ?\("([^"]*)"\).*?^}\n', text, re.S | re.M)), reverse=True)
    counts = [int(c) for c in re.findall(r'Rule Element Count: (\d+)', text)]
    return {'nested': nested, 'rules': sizes, 'elements': sum(counts)}


def check(path):
    found = stats(path)
    for condition in found['nested'][:5]:
        print('NESTED:', condition)
    print('nested array function problems:', len(found['nested']))
    if found['rules']:
        print(f'rules: {len(found["rules"])}   elements: {found["elements"]}   biggest: ' +
              ', '.join(f'{n} ({s:.1f} KB)' for s, n in found['rules'][:3]))
    return len(found['nested'])


def compile(path):
    """Compiles one .ostw file with tools/compile.sh, from its own folder (imports in the main file resolve from there).
    Returns (the compiler's error lines, the path of the compiled code, or None when nothing came out)."""
    import subprocess
    path = os.path.abspath(path)
    result = subprocess.run([os.path.join(LIB, 'tools', 'compile.sh'), path], cwd=os.path.dirname(path), capture_output=True, text=True)
    output = result.stdout + result.stderr
    errors = [line.strip() for line in output.split('\n') if 'Error at' in line or 'crashed' in line or 'exception' in line.lower()]
    size = re.search(r'--- output: (\d+) bytes', output)
    return errors, (path + '.out.txt' if size and int(size.group(1)) > 0 else None)


def coverage(modules=None, examples=None):
    """The macros, methods and constants of modules (default: the library's) that no example uses: [(module, name)]."""
    folder = examples or os.path.join(LIB, 'examples')
    sources = [re.sub(r'//[^\n]*', '', open(os.path.join(folder, f), encoding='utf-8').read())
               for f in sorted(os.listdir(folder)) if f.endswith('.ostw')]
    text = '\n'.join(sources)
    unused = []
    for m in (modules if modules is not None else library_modules()):
        for name in [e['name'] for e in module_info(m)[1]] + [c[0] for c in constants(m)]:
            if not re.search(r'\b' + name + r'\b', text):
                unused.append((m, name))
    return unused


# ---------- README ----------

def flagged_names(entries):
    """Macros that use an array function directly or through another flagged macro."""
    flagged = set()
    changed = True
    while changed:
        changed = False
        for e in entries:
            if e['kind'] == 'void' or e['name'] in flagged:
                continue
            if any(f + '(' in e['body'] for f in ARRAY_FUNCS) or any(re.search(r'\b' + n + r'\(', e['body']) for n in flagged):
                flagged.add(e['name'])
                changed = True
    return flagged


MODULES_MARKER = '<!-- module reference: generated by tools/libtools.py readme -->'


def write_readme(readme_path, categories, flagged, strip=''):
    """Rewrites one README: the count line and one collapsible section per module.
    strip is taken off the front of module paths where they're shown (another repository's README shows its own paths)."""
    path = os.path.join(LIB, readme_path)
    old = open(path, encoding='utf-8').read()
    head = old.partition(MODULES_MARKER)[0] if MODULES_MARKER in old else old.partition('\n## `')[0]
    head = re.sub(r'\n## Module reference\s*$', '', head.rstrip('\n'))
    modules = [m for _, members in categories for m in members]
    infos = {m: module_info(m) for m in modules}
    total = sum(len(infos[m][1]) for m in modules)
    head = re.sub(r'^\d+ macros and methods in \d+ modules', f'{total} macros and methods in {len(modules)} modules', head, flags=re.M)
    sections = []
    for category, members in categories:
        sections.append(f'### {category}\n')
        for m in members:
            banner, items = infos[m]
            count = len(items) + len(constants(m))
            lines = []
            for line in banner:
                if line.strip() == '':
                    lines.append('')
                elif line.startswith('      '):
                    lines.append('&nbsp;&nbsp;&nbsp;&nbsp;' + md(line.strip()))
                else:
                    lines.append(md(line[2:] if line.startswith('  ') else line.strip()))
            # the summary is the banner's first sentence; the banner lines it fills are left out of the body
            joined, used = '', 0
            for line in banner:
                if not line.strip():
                    break
                joined, used = (joined + ' ' + line.strip()).strip(), used + 1
                if re.search(r'\.$|\.\s', joined):
                    break
            sentence = re.match(r'.*?\.(?=\s|$)', joined)
            summary = html.escape(sentence.group(0) if sentence else joined, quote=False)
            rest = joined[len(sentence.group(0)):].strip() if sentence else ''
            lines = ([md(rest)] if rest else []) + lines[used:]
            text = f'<details>\n<summary><code>{m[len(strip):]}.ostw</code> ({count}): {summary}</summary>\n\n'
            if any(l.strip() for l in lines):
                text += '  \n'.join(lines).strip('\n') + '\n\n'
            text += '| | Name | Description |\n|---|---|---|\n'
            for e in items:
                kind = 'method' if e['kind'] == 'void' else e['kind']
                flag = '⚠' if e['name'] in flagged else ''
                text += f'| {flag} | `{e["head"]}` → {kind} | {md(e["comment"])} |\n'
            consts = constants(m)
            if consts:
                text += '\nConstants: ' + ', '.join(f'`{n}` = {v}' for n, v in consts) + '\n'
            text += '\n</details>\n'
            sections.append(text)
    new = head.rstrip('\n') + '\n\n## Module reference\n\n' + MODULES_MARKER + '\n\n' + '\n'.join(sections)
    open(path, 'w', encoding='utf-8').write(new)
    print(f'{readme_path} written: {total} declarations in {len(modules)} modules')


# ---------- structs ----------

def check_structs(root=LIB):
    """Every `single struct` in the .ostw files under root that has a static Slot(...) or ...Field numbers: its fields, the
    Slot parameters, the array Slot builds and the ...Field numbers must all be in the same order. Returns the problems."""
    problems, seen = [], 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if not d.startswith('.')]
        for name in sorted(filenames):
            if not name.endswith('.ostw'):
                continue
            path = os.path.join(dirpath, name)
            text = open(path, encoding='utf-8').read()
            for m in re.finditer(r'^single struct (\w+)\s*\{(.*?)^\}', text, re.S | re.M):
                struct, body = m.group(1), m.group(2)
                where = f'{os.path.relpath(path, root)}: {struct}'
                fields = re.findall(r'^\s+public (?!static)[\w\[\]]+ (\w+);', body, re.M)
                numbers = {f: int(n) for f, n in re.findall(r'^\s+public static Number (\w+)Field: (\d+);', body, re.M)}
                slot = re.search(r'public static Any\[\] Slot\((.*?)\):\s*\[(.*?)\];', body, re.S)
                if not slot and not numbers:
                    continue
                seen += 1
                for f, n in numbers.items():
                    if f not in fields:
                        problems.append(f'{where}: {f}Field names no field')
                    elif fields.index(f) != n:
                        problems.append(f'{where}: {f}Field is {n}, but {f} is field {fields.index(f)}')
                for i, f in enumerate(fields):
                    if numbers and f not in numbers:
                        problems.append(f'{where}: no {f}Field (it would be {i})')
                if slot:
                    params = [p.split()[-1] for p in slot.group(1).split(',') if p.strip()]
                    built = [x.strip() for x in slot.group(2).split(',')]
                    expected = [f[0].lower() + f[1:] for f in fields]
                    if params != expected:
                        problems.append(f'{where}: Slot parameters {params} are not the fields in order {expected}')
                    if built != params:
                        problems.append(f'{where}: Slot builds {built}, not its parameters in order')
    print(f'{seen} structs checked, {len(problems)} problems')
    for p in problems:
        print('  ' + p)
    return problems


def readme():
    write_readme('README.md', entry_categories('library.ostw') + [(heading, [m]) for heading, m in SEPARATE],
                 flagged_names(all_entries()))


if __name__ == '__main__':
    command = sys.argv[1] if len(sys.argv) > 1 else ''
    if command == 'harness':
        harness(sys.argv[2])
    elif command == 'check':
        sys.exit(1 if check(sys.argv[2]) else 0)
    elif command == 'readme':
        readme()
    elif command == 'structs':
        sys.exit(1 if check_structs() else 0)
    elif command == 'coverage':
        unused = coverage()
        for module, name in unused:
            print(f'  {module}: {name}')
        print(f'{len(unused)} not used by any example')
        sys.exit(1 if unused else 0)
    else:
        print(__doc__)
