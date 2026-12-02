#!/usr/bin/env python3
"""Encode numbers or vectors for the OSTW library's base1024 decoders.

Usage:
    python3 encode_base1024.py <accuracy> <vectors|numbers> "<values>"
    python3 encode_base1024.py <accuracy> <vectors|numbers> --file values.txt

accuracy is 0.25, 0.1, 0.01 or 0.001 (matching base1024-acc0_25.ostw ... base1024-acc0_001.ostw).
Values can be pasted in any form that contains the numbers, e.g. the dev tools' VectorCodeText:
    "Vector(12.35, 1.2, -45.67), Vector(3, 4, 5)"   or   "1, 2.5, -3"

Prints an OSTW string array to paste into your code, e.g.
    globalvar define spawnData;
    spawnData = ["...", "..."];
then read it with e.g. TenthVectorAt(base1024Table, spawnData, 0).

Before printing, the script decodes its own output with the exact formulas the OSTW macros use,
so if it prints data, the data decodes correctly.
"""
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

# Per accuracy: vector layout (characters, per string, bits per axis, offset, scale)
# and number layout (characters, per string, offset, scale). Must match the .ostw files.
FORMATS = {
    '0.25':  dict(vec_chars=4, vec_per=32, vec_bits=13, vec_offset=4096,    vec_scale=4,    num_chars=2, num_per=64, num_offset=524288,  num_scale=4),
    '0.1':   dict(vec_chars=5, vec_per=25, vec_bits=16, vec_offset=32768,   vec_scale=10,   num_chars=2, num_per=64, num_offset=524288,  num_scale=10),
    '0.01':  dict(vec_chars=6, vec_per=21, vec_bits=20, vec_offset=524288,  vec_scale=100,  num_chars=2, num_per=64, num_offset=524288,  num_scale=100),
    '0.001': dict(vec_chars=7, vec_per=18, vec_bits=23, vec_offset=4194304, vec_scale=1000, num_chars=3, num_per=42, num_offset=8388608, num_scale=1000),
}


def load_table():
    """Reads the 1024-character table out of base1024.ostw (the nested custom string in Base1024Table)."""
    source = open(os.path.join(HERE, 'base1024.ostw'), encoding='utf-8').read()
    expression = source.split('String Base1024Table(): ', 1)[1]
    position = 0

    def parse():
        nonlocal position
        while expression[position] in ' ,':
            position += 1
        if expression[position] == '<':
            position += 1
            end = expression.index('"', position + 1)
            template = expression[position + 1:end]
            position = end + 1
            parts = []
            while True:
                while expression[position] in ' ,':
                    position += 1
                if expression[position] == '>':
                    position += 1
                    break
                parts.append(parse())
            return re.sub(r'<(\d)>', lambda match: parts[int(match.group(1))], template)
        if expression[position] == '"':
            end = expression.index('"', position + 1)
            text = expression[position + 1:end]
            position = end + 1
            return text
        raise ValueError('could not read Base1024Table() from base1024.ostw')

    table = parse()
    if len(table) != 1024 or len(set(table)) != 1024:
        raise ValueError('Base1024Table() should be 1024 different characters')
    return table


def pack_fields(fields, bits_each, characters):
    """Packs whole-number fields (most significant first) into base-1024 digits."""
    total = 0
    for field in fields:
        total = (total << bits_each) | field
    total <<= characters * 10 - bits_each * len(fields)
    return [(total >> (10 * (characters - 1 - position))) & 1023 for position in range(characters)]


def to_field(value, scale, offset, bits):
    field = round(value * scale) + offset
    if not 0 <= field < 2 ** bits:
        low = -offset / scale
        high = (2 ** bits - 1 - offset) / scale
        raise ValueError(f'{value} is outside the range this accuracy can store ({low} to {high})')
    return field


# ---------- Decoding, written exactly like the OSTW macros ----------

def decode_vector(accuracy, table, data, index):
    f = FORMATS[accuracy]
    text = data[math.floor(index / f['vec_per'])]
    start = index % f['vec_per'] * f['vec_chars']
    d = [table.index(text[start + k]) for k in range(f['vec_chars'])]
    floor = math.floor
    if accuracy == '0.25':
        axes = [d[0] * 8 + floor(d[1] / 128), (d[1] % 128) * 64 + floor(d[2] / 16), (d[2] % 16) * 512 + floor(d[3] / 2)]
    elif accuracy == '0.1':
        axes = [d[0] * 64 + floor(d[1] / 16), (d[1] % 16) * 4096 + d[2] * 4 + floor(d[3] / 256), (d[3] % 256) * 256 + floor(d[4] / 4)]
    elif accuracy == '0.01':
        axes = [d[0] * 1024 + d[1], d[2] * 1024 + d[3], d[4] * 1024 + d[5]]
    else:
        axes = [d[0] * 8192 + d[1] * 8 + floor(d[2] / 128), (d[2] % 128) * 65536 + d[3] * 64 + floor(d[4] / 16),
                (d[4] % 16) * 524288 + d[5] * 512 + floor(d[6] / 2)]
    return [(axis - f['vec_offset']) / f['vec_scale'] for axis in axes]


def decode_number(accuracy, table, data, index):
    f = FORMATS[accuracy]
    text = data[math.floor(index / f['num_per'])]
    start = index % f['num_per'] * f['num_chars']
    d = [table.index(text[start + k]) for k in range(f['num_chars'])]
    whole = d[0] * 1024 + d[1] if f['num_chars'] == 2 else d[0] * 1048576 + d[1] * 1024 + d[2]
    return (whole - f['num_offset']) / f['num_scale']


def item_count(data, per_string, characters):
    return (len(data) - 1) * per_string + len(data[-1]) // characters


# ---------- Encoding ----------

def encode(accuracy, kind, values, table):
    f = FORMATS[accuracy]
    if kind == 'vectors':
        if len(values) % 3:
            raise ValueError(f'found {len(values)} numbers, which is not a whole number of vectors (3 numbers each)')
        items = [values[i:i + 3] for i in range(0, len(values), 3)]
        chars, per = f['vec_chars'], f['vec_per']
        digits = [pack_fields([to_field(v, f['vec_scale'], f['vec_offset'], f['vec_bits']) for v in item], f['vec_bits'], chars) for item in items]
    else:
        items = values
        chars, per = f['num_chars'], f['num_per']
        # A single number sits in the low bits (the decoder reads d0 * 1048576 + d1 * 1024 + d2);
        # 3-character numbers stay under 2^24 so the workshop math is exact.
        bits = 20 if chars == 2 else 24
        digits = [pack_fields([to_field(v, f['num_scale'], f['num_offset'], bits)], chars * 10, chars) for v in items]
    strings = []
    for start in range(0, len(digits), per):
        strings.append(''.join(table[d] for group in digits[start:start + per] for d in group))
    return items, strings


def main():
    args = sys.argv[1:]
    if len(args) < 3 or args[0] not in FORMATS or args[1] not in ('vectors', 'numbers'):
        print(__doc__)
        sys.exit(1)
    accuracy, kind = args[0], args[1]
    raw = open(args[3], encoding='utf-8').read() if args[2] == '--file' else ' '.join(args[2:])
    values = [float(text) for text in re.findall(r'-?\d+(?:\.\d+)?(?:[eE]-?\d+)?', raw)]
    if not values:
        sys.exit('no numbers found')
    table = load_table()
    items, strings = encode(accuracy, kind, values, table)

    # Self-check: decode with the macro formulas and compare.
    step = 1 / FORMATS[accuracy]['vec_scale' if kind == 'vectors' else 'num_scale']
    worst = 0
    count = item_count(strings, FORMATS[accuracy]['vec_per' if kind == 'vectors' else 'num_per'],
                       FORMATS[accuracy]['vec_chars' if kind == 'vectors' else 'num_chars'])
    assert count == len(items), (count, len(items))
    for index, item in enumerate(items):
        decoded = decode_vector(accuracy, table, strings, index) if kind == 'vectors' else [decode_number(accuracy, table, strings, index)]
        original = item if kind == 'vectors' else [item]
        for got, wanted in zip(decoded, original):
            worst = max(worst, abs(got - wanted))
    assert worst <= step / 2 + 1e-9, f'self-check failed: off by {worst}'
    for text in strings:
        assert '"' not in text and '\\' not in text and len(text) <= 128

    print('[' + ', '.join(f'"{text}"' for text in strings) + ']')
    total = sum(len(text) for text in strings)
    print(f'// {len(items)} {kind}, {total} characters in {len(strings)} string(s), '
          f'rounded by at most {worst:.4g} (accuracy {accuracy})', file=sys.stderr)


if __name__ == '__main__':
    main()
