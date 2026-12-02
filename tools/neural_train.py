"""Trains a network for ai/neural.ostw outside the game and prints its weights as OSTW arrays to paste into your mode.
The network is the library's: inputs -> hidden (tanh) -> outputs (tanh, -1 to 1), up to 8 inputs, hidden neurons and outputs,
8 weight slots per neuron. Training is the same as TrainNetwork (one example at a time).

    python3 tools/neural_train.py data.csv --inputs 3 --hidden 6 --outputs 2 [--epochs 2000] [--rate 0.2] [--seed 1]
    python3 tools/neural_train.py --demo          (learns XOR)

data.csv: one example per line, the input numbers then the target numbers (targets -1 to 1), separated by commas.
Lines starting with # are skipped. Scale inputs to about -1..1 first (ScaledInput does that in game).
"""
import argparse, math, random, sys


def at(a, i):
    i = int(i)
    return a[i] if 0 <= i < len(a) else 0


def tanh(x):
    return 2 / (1 + 2.718282 ** max(-60, min(60, -2 * x))) - 1


def layer(inputs, weights, biases):
    return [tanh(b + sum(at(weights, n * 8 + j) * at(inputs, j) for j in range(8))) for n, b in enumerate(biases)]


def train_step(net, inputs, targets, rate):
    hw, hb, ow, ob = net
    hidden = layer(inputs, hw, hb)
    outputs = layer(hidden, ow, ob)
    oe = [(at(targets, i) - y) * (1 - y * y) for i, y in enumerate(outputs)]
    he = [sum(at(ow, k * 8 + i) * at(oe, k) for k in range(8)) * (1 - h * h) for i, h in enumerate(hidden)]
    ow = [w + rate * at(oe, i // 8) * at(hidden, i % 8) for i, w in enumerate(ow)]
    ob = [b + rate * at(oe, i) for i, b in enumerate(ob)]
    hw = [w + rate * at(he, i // 8) * at(inputs, i % 8) for i, w in enumerate(hw)]
    hb = [b + rate * at(he, i) for i, b in enumerate(hb)]
    return hw, hb, ow, ob


def error(net, examples):
    hw, hb, ow, ob = net
    total = 0
    for inputs, targets in examples:
        out = layer(layer(inputs, hw, hb), ow, ob)
        total += sum((o - t) ** 2 for o, t in zip(out, targets)) / len(out)
    return total / len(examples)


def ostw_array(values):
    return '[' + ', '.join(f'{round(v, 4):g}' for v in values) + ']'


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('csv', nargs='?')
    parser.add_argument('--inputs', type=int)
    parser.add_argument('--hidden', type=int, default=6)
    parser.add_argument('--outputs', type=int)
    parser.add_argument('--epochs', type=int, default=2000)
    parser.add_argument('--rate', type=float, default=0.2)
    parser.add_argument('--seed', type=int, default=1)
    parser.add_argument('--demo', action='store_true')
    a = parser.parse_args()
    if a.demo:
        examples = [([-1, -1], [-1]), ([-1, 1], [1]), ([1, -1], [1]), ([1, 1], [-1])]
        a.inputs, a.outputs = 2, 1
    else:
        if not (a.csv and a.inputs and a.outputs):
            parser.error('give a csv file with --inputs and --outputs (or --demo)')
        examples = []
        for line in open(a.csv, encoding='utf-8'):
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            numbers = [float(x) for x in line.split(',')]
            if len(numbers) != a.inputs + a.outputs:
                sys.exit(f'line has {len(numbers)} numbers, expected {a.inputs + a.outputs}: {line}')
            examples.append((numbers[:a.inputs], numbers[a.inputs:]))
    for name, value in (('inputs', a.inputs), ('hidden', a.hidden), ('outputs', a.outputs)):
        if not 1 <= value <= 8:
            sys.exit(f'--{name} must be 1 to 8 (the library layers have 8 slots)')
    random.seed(a.seed)
    net = ([random.uniform(-1, 1) for _ in range(a.hidden * 8)], [0.0] * a.hidden, [random.uniform(-1, 1) for _ in range(a.outputs * 8)], [0.0] * a.outputs)
    for epoch in range(a.epochs):
        random.shuffle(examples)
        for inputs, targets in examples:
            net = train_step(net, inputs, targets, a.rate)
    hw, hb, ow, ob = net
    print(f'// trained on {len(examples)} examples for {a.epochs} epochs: average squared error {error(net, examples):.4f}')
    print(f'hiddenWeights = {ostw_array(hw)};')
    print(f'hiddenBiases = {ostw_array(hb)};')
    print(f'outputWeights = {ostw_array(ow)};')
    print(f'outputBiases = {ostw_array(ob)};')


if __name__ == '__main__':
    main()
