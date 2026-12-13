"""Runs every check the library has, one after another, and says whether anything regressed. Run it before committing.
    python3 tests/check_all.py                 everything (a few minutes: it compiles every mode, one at a time)
    python3 tests/check_all.py examples ...    only the steps named

    structs     each single struct's fields, Slot(...) and ...Field numbers agree
    readme      README.md (and the game kits' README) is what the source comments make
    harness     a mode calling every macro and method compiles, with no nested array functions
    examples    every example compiles, fits Overwatch's element limit, and has no rule that's too big
    kits        the game kits' mode calling every kit macro and method compiles (when the kits are next to the library)
    coverage    every macro, method and constant (the kits' too) is used by an example
    simulate    tests/simulate.py: both projectile pools' step methods, line for line in Python
    tests       tests/selftest.py writes the two in-game test modes, and both compile and fit

What it can't check is Overwatch itself: run tests/self-test.ostw and tests/game-test.ostw in a custom game for that.
"""
import os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(LIB, 'tools'))
import libtools as L

KITS = os.path.join(os.path.dirname(LIB), 'OSTW game kits')
K = None
if os.path.isfile(os.path.join(KITS, 'tools', 'kittools.py')):
    sys.path.insert(0, os.path.join(KITS, 'tools'))
    import kittools as K

ELEMENT_LIMIT = 32768        # Overwatch's limit for a whole mode
RULE_WARN, RULE_LIMIT = 25, 30   # KB: rules near 30 KB have been too big to paste; 21 KB has always worked
SCRATCH = tempfile.mkdtemp(prefix='ostw-checks-')
results = []                 # (step, ok, message)


def report(step, ok, message):
    results.append((step, ok, message))
    print(f'  {"ok  " if ok else "FAIL"}  {message}')


def compiled(step, path, mode_limits=True):
    """Compiles path and reports what's wrong with it. Pasteable modes also have to fit Overwatch's limits."""
    name = os.path.relpath(path, LIB) if path.startswith(LIB) else os.path.basename(path)
    errors, out = L.compile(path)
    if errors or not out:
        report(step, False, f'{name}: {errors[0] if errors else "no output"}')
        return
    found = L.stats(out)
    biggest = found['rules'][0] if found['rules'] else (0, '')
    problems = []
    if found['nested']:
        problems.append(f'{len(found["nested"])} nested array functions')
    if mode_limits and found['elements'] > ELEMENT_LIMIT:
        problems.append(f'{found["elements"]} elements (the limit is {ELEMENT_LIMIT})')
    if mode_limits and biggest[0] > RULE_LIMIT:
        problems.append(f'rule "{biggest[1]}" is {biggest[0]:.1f} KB')
    note = f'{found["elements"]} elements, biggest rule {biggest[0]:.1f} KB'
    if mode_limits and RULE_WARN < biggest[0] <= RULE_LIMIT:
        note += f' (near the limit: "{biggest[1]}")'
    report(step, not problems, f'{name}: ' + ('; '.join(problems) if problems else note))


def step_structs():
    problems = L.check_structs()
    report('structs', not problems, f'{len(problems)} problems')


def step_readme():
    pairs = [(os.path.join(LIB, 'README.md'), L.readme)]
    if K:
        pairs.append((os.path.join(KITS, 'README.md'), K.readme))
    for path, write in pairs:
        before = open(path, encoding='utf-8').read()
        write()
        after = open(path, encoding='utf-8').read()
        if after != before:
            open(path, 'w', encoding='utf-8').write(before)
            report('readme', False, f'{os.path.basename(os.path.dirname(path))}/README.md is out of date: run its readme command')
        else:
            report('readme', True, f'{os.path.basename(os.path.dirname(path))}/README.md is up to date')


def step_harness():
    path = os.path.join(SCRATCH, 'harness.ostw')
    L.harness(path)
    compiled('harness', path, mode_limits=False)


def step_examples():
    folder = os.path.join(LIB, 'examples')
    for name in sorted(os.listdir(folder)):
        if name.endswith('.ostw'):
            compiled('examples', os.path.join(folder, name))


def step_kits():
    if not K:
        report('kits', True, 'the game kits are not next to the library: skipped')
        return
    path = os.path.join(SCRATCH, 'kits-harness.ostw')
    K.harness(path)
    compiled('kits', path, mode_limits=False)


def step_coverage():
    modules = L.library_modules() + (K.kit_modules() if K else [])
    unused = L.coverage(modules)
    report('coverage', not unused, 'every macro, method and constant is used by an example' if not unused else
           f'{len(unused)} unused: ' + ', '.join(name for _, name in unused[:10]))


def step_simulate():
    result = subprocess.run([sys.executable, os.path.join(HERE, 'simulate.py')], capture_output=True, text=True)
    lines = result.stdout.strip().split('\n')
    for line in lines:
        if line.startswith('FAIL'):
            print('        ' + line)
    report('simulate', result.returncode == 0, lines[-1] if lines else result.stderr.strip()[:200])


def step_tests():
    result = subprocess.run([sys.executable, os.path.join(HERE, 'selftest.py')], capture_output=True, text=True)
    if result.returncode != 0:
        report('tests', False, 'selftest.py failed: ' + result.stderr.strip()[-200:])
        return
    for name in ('self-test.ostw', 'game-test.ostw'):
        compiled('tests', os.path.join(HERE, name))


STEPS = {'structs': step_structs, 'readme': step_readme, 'harness': step_harness, 'examples': step_examples, 'kits': step_kits,
         'coverage': step_coverage, 'simulate': step_simulate, 'tests': step_tests}

if __name__ == '__main__':
    chosen = sys.argv[1:] or list(STEPS)
    unknown = [c for c in chosen if c not in STEPS]
    if unknown:
        sys.exit(f'unknown steps: {", ".join(unknown)} (the steps are {", ".join(STEPS)})')
    try:
        for name in chosen:
            print(f'{name}:')
            STEPS[name]()
    finally:
        shutil.rmtree(SCRATCH, ignore_errors=True)
    failed = [r for r in results if not r[1]]
    print(f'\n{len(results) - len(failed)} of {len(results)} checks passed' + ('' if not failed else ':'))
    for step, _, message in failed:
        print(f'  {step}: {message}')
    sys.exit(1 if failed else 0)
