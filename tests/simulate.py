"""Simulates the two projectile pools' step methods in Python, line for line, in a small made-up world (a floor, boxes for
walls, capsule-shaped players), and checks what they do in a set of scenarios.
    python3 tests/simulate.py

It checks the logic, not Overwatch itself: ray casts, the cross product (the usual formula, as the library assumes) and
DirectionFromAngles (0 is forward, 90 is left) are modelled here. The ports follow projectiles/bmpw.ostw
(StepArcProjectiles) and projectiles/custom.ostw (StepFlyingProjectiles, StepLandedProjectiles, BurstProjectile and
the Fire... methods); when one of those changes, change its port here too.
"""
import math, random, sys

TICK = 0.016


# ---------- vectors ----------

def add(a, b): return (a[0] + b[0], a[1] + b[1], a[2] + b[2])
def sub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def mul(a, k): return (a[0] * k, a[1] * k, a[2] * k)
def dot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def cross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
def length(a): return math.sqrt(dot(a, a))
def dist(a, b): return length(sub(a, b))
def normalize(a):
    n = length(a)
    return (0.0, 0.0, 0.0) if n == 0 else mul(a, 1 / n)
def towards(a, b): return normalize(sub(b, a))
def direction_from_angles(h, v):
    h, v = math.radians(h), math.radians(v)
    return (math.sin(h) * math.cos(v), -math.sin(v), math.cos(h) * math.cos(v))
def closest_point_on_segment(p, a, b):
    ab = sub(b, a)
    d = dot(ab, ab)
    t = 0 if d == 0 else max(0, min(1, dot(sub(p, a), ab) / d))
    return add(a, mul(ab, t))
def at(value, index):
    """Value In Array: 0 for a missing index or a value that isn't an array."""
    return value[index] if isinstance(value, list) and 0 <= index < len(value) else 0
def count(value): return len(value) if isinstance(value, list) else 0

UP, DOWN, FORWARD, LEFT = (0, 1, 0), (0, -1, 0), (0, 0, 1), (1, 0, 0)
ZERO = (0.0, 0.0, 0.0)


# ---------- the world ----------

class Player:
    def __init__(self, name, team, position, facing=FORWARD, health=200):
        self.name, self.team, self.position, self.facing = name, team, position, normalize(facing)
        self.health = self.max_health = health
        self.radius, self.eye_height = 0.35, 1.6
        self.pushed = ZERO

    @property
    def alive(self): return self.health > 0
    @property
    def eye(self): return add(self.position, (0, self.eye_height, 0))
    def __repr__(self): return self.name


class World:
    def __init__(self, players=(), walls=()):
        self.time = 0.0
        self.players = list(players)
        self.walls = list(walls)          # (low corner, high corner, gone after this time or None)

    def solid(self):
        return [(lo, hi) for lo, hi, gone in self.walls if gone is None or self.time < gone]

    def living(self, team='all'):
        return [p for p in self.players if p.alive and (team == 'all' or p.team == team)]

    def _box_hit(self, a, b, lo, hi):
        """Fraction along a->b where it enters the box, and the box face's normal."""
        t0, t1, normal = 0.0, 1.0, None
        for axis in range(3):
            d = b[axis] - a[axis]
            if abs(d) < 1e-12:
                if a[axis] < lo[axis] or a[axis] > hi[axis]:
                    return None
                continue
            ta, tb = (lo[axis] - a[axis]) / d, (hi[axis] - a[axis]) / d
            n = [0, 0, 0]
            n[axis] = -1 if d > 0 else 1
            if ta > tb:
                ta, tb = tb, ta
            if ta > t0:
                t0, normal = ta, tuple(n)
            t1 = min(t1, tb)
            if t0 > t1:
                return None
        return (t0, normal or tuple(mul(normalize(sub(b, a)), -1)))

    def _surface_hit(self, a, b):
        best = None
        if a[1] >= 0 > b[1]:
            best = (a[1] / (a[1] - b[1]), UP)
        for lo, hi in self.solid():
            h = self._box_hit(a, b, lo, hi)
            if h and (best is None or h[0] < best[0]):
                best = h
        return best

    def _player_hit(self, a, b, players):
        """The first player whose capsule the segment enters, and the fraction."""
        best = None
        for p in players:
            bottom, top = add(p.position, (0, p.radius, 0)), p.eye
            steps = 240
            for k in range(steps + 1):
                t = k / steps
                q = add(a, mul(sub(b, a), t))
                if dist(q, closest_point_on_segment(q, bottom, top)) <= p.radius:
                    lo, hi = max(0, (k - 1) / steps), t
                    for _ in range(20):
                        mid = (lo + hi) / 2
                        q = add(a, mul(sub(b, a), mid))
                        if dist(q, closest_point_on_segment(q, bottom, top)) <= p.radius:
                            hi = mid
                        else:
                            lo = mid
                    if best is None or hi < best[0]:
                        best = (hi, p)
                    break
        return best

    def ray_hit_position(self, a, b, include=None):
        surface = self._surface_hit(a, b)
        player = self._player_hit(a, b, [p for p in (include or []) if p and p.alive])
        hits = [h[0] for h in (surface, player) if h]
        return add(a, mul(sub(b, a), min(hits))) if hits else b

    def ray_hit_player(self, a, b, include):
        surface = self._surface_hit(a, b)
        player = self._player_hit(a, b, [p for p in (include or []) if p and p.alive])
        if player and (surface is None or player[0] <= surface[0]):
            return player[1]
        return None

    def ray_hit_normal(self, a, b):
        surface = self._surface_hit(a, b)
        return surface[1] if surface else ZERO

    def in_line_of_sight(self, a, b):
        return self._surface_hit(a, b) is None


# ---------- projectiles/bmpw.ostw: arc projectiles ----------
# slot fields (ArcProjectile)
START, VELOCITY, GRAVITY, START_TIME, RADIUS, END_TIME, STATE, TARGETS, HIT_PLAYER, HIT_POSITION, WALLS_CHECKED_UNTIL, \
    SHOOTER, WALL_AHEAD, END_OF_LIFE, LOOK = range(15)


def arc_position(start, velocity, gravity, seconds):
    return add(start, mul(add(velocity, mul(gravity, seconds / 2)), seconds))


def arc_position_at(pool, slot, time):
    s = pool[slot]
    return arc_position(s[START], s[VELOCITY], s[GRAVITY], time - s[START_TIME])


def position_of_arc(pool, slot, now):
    return arc_position_at(pool, slot, min(now, pool[slot][END_TIME]))


def velocity_of_arc(pool, slot, now):
    s = pool[slot]
    return add(s[VELOCITY], mul(s[GRAVITY], min(now, s[END_TIME]) - s[START_TIME]))


def free_arc_slot(pool, now):
    for k, s in enumerate(pool):
        if at(s, STATE) == 0 or (at(s, STATE) == 2 and now > at(s, END_TIME) + 1):
            return k
    return -1


def first_ended_arc(pool):
    for k, s in enumerate(pool):
        if at(s, STATE) == 2:
            return k
    return -1


def launch_arc(pool, now, start, velocity, targets, shooter=None, look=0, gravity=(0, -5, 0), radius=0, lifetime=3):
    slot = free_arc_slot(pool, now)
    if slot >= 0:
        pool[slot] = [start, velocity, gravity, now, radius, now + lifetime, 1, targets, None, start, now, shooter, 0, now + lifetime, look]
    return slot


def fire_arc(pool, world, shooter, speed=20, look=0, gravity=(0, -5, 0), radius=0, lifetime=3):
    enemies = [p for p in world.players if (shooter.team == 'all' or p.team != shooter.team) and p is not shooter]
    return launch_arc(pool, world.time, add(shooter.eye, mul(shooter.facing, radius * 0.5)), mul(shooter.facing, max(0, speed)), enemies,
                      shooter, look, gravity, radius, lifetime)


def end_arc(pool, slot, now):
    if pool[slot][STATE] == 1:
        position = position_of_arc(pool, slot, now)
        pool[slot][END_TIME], pool[slot][STATE], pool[slot][HIT_POSITION] = now, 2, position


def step_arc(pool, world, step=0.08):
    now = world.time
    for c in range(len(pool)):
        s = pool[c]
        if at(s, STATE) == 1 and now >= s[END_TIME]:
            w0 = arc_position_at(pool, c, s[END_TIME] - 0.1)
            w1 = arc_position_at(pool, c, s[END_TIME] + 0.1)
            w2 = world.ray_hit_position(w0, w1, s[TARGETS]) if s[WALL_AHEAD] == 1 and s[RADIUS] < 1 else arc_position_at(pool, c, s[END_TIME])
            if s[WALL_AHEAD] == 1 and s[RADIUS] < 1 and w2 == w1:
                s[END_TIME], s[WALL_AHEAD] = s[END_OF_LIFE], 0
            else:
                s[STATE], s[HIT_POSITION] = 2, w2
        elif at(s, STATE) == 1:
            here = position_of_arc(pool, c, now)
            living = [p for p in s[TARGETS] if p]
            target = min(living, key=lambda p: dist(p.position, here)) if living else None
            toward = sub(closest_point_on_segment(here, target.position, target.eye), here) if target else here
            if target is not None and length(toward) <= s[RADIUS] + length(velocity_of_arc(pool, c, now)) * step * 2 + 1:
                heading = normalize(velocity_of_arc(pool, c, now))
                toward = sub(toward, mul(heading, dot(toward, heading)))
                shift = mul(normalize(toward), min(length(toward), s[RADIUS]))
                t_from, t_to = max(s[START_TIME], now - step), min(s[END_TIME], now + step)
                a, b = add(arc_position_at(pool, c, t_from), shift), add(arc_position_at(pool, c, t_to), shift)
                hit = world.ray_hit_player(a, b, s[TARGETS])
                if hit is not None:
                    met = world.ray_hit_position(a, b, s[TARGETS])
                    s[END_TIME] = max(now, t_from + (t_to - t_from) * dist(a, met) / max(0.001, dist(a, b)))
                    s[STATE], s[HIT_PLAYER], s[HIT_POSITION] = 2, hit, sub(met, shift)
            if s[STATE] == 1 and s[WALLS_CHECKED_UNTIL] < min(s[END_TIME], now + step * 2):
                f, t = s[WALLS_CHECKED_UNTIL], min(s[END_TIME], s[WALLS_CHECKED_UNTIL] + 0.5)
                pf, pt = arc_position_at(pool, c, f), arc_position_at(pool, c, t)
                h = world.ray_hit_position(pf, pt, s[TARGETS])
                if s[RADIUS] >= 1 and h == pt:
                    right = mul(normalize(cross(DOWN, add(towards(pf, pt), mul(FORWARD, 0.0001)))), s[RADIUS] * 1.1547)
                    up = cross(towards(pf, pt), right)
                    for start_offset, end_offset in ((right, add(mul(right, 0.5), mul(up, 0.866))),
                                                     (add(mul(right, -0.5), mul(up, 0.866)), mul(right, -1)),
                                                     (add(mul(right, -0.5), mul(up, -0.866)), add(mul(right, 0.5), mul(up, -0.866)))):
                        if h == pt:
                            ls, le = add(pf, start_offset), add(pt, end_offset)
                            lh = world.ray_hit_position(ls, le, s[TARGETS])
                            if lh != le:
                                h = add(pf, mul(sub(pt, pf), dist(ls, lh) / max(0.001, dist(ls, le))))
                if h != pt:
                    moment = f + (t - f) * dist(pf, h) / max(0.001, dist(pf, pt))
                    s[END_TIME], s[WALLS_CHECKED_UNTIL], s[WALL_AHEAD] = moment, moment, 1
                else:
                    s[WALLS_CHECKED_UNTIL] = t


def run_arc(world, pool, until, step=0.08, on_tick=None, jitter=None):
    """Advances time in ticks, stepping the pool every step seconds (or at random intervals with jitter)."""
    next_step = 0.0
    rng = random.Random(7)
    while world.time < until:
        if on_tick:
            on_tick(world)
        if world.time >= next_step - 1e-9:
            step_arc(pool, world, step)
            next_step = world.time + (rng.uniform(*jitter) if jitter else step)
        world.time += TICK


# ---------- projectiles/custom.ostw: custom projectiles ----------
# slot fields (CustomProjectile)
POSITION, C_VELOCITY, OWNER, C_START_TIME, TARGET, KIND, AMOUNT, C_RADIUS, LIFETIME, EXTRA, C_GRAVITY, PLAYERS_HIT, LAST_STEP = range(13)
STRAIGHT, HOMING, BOUNCING, BOOMERANG, STICKY, CLUSTER, PIERCING, MINE, GRAVITY_WELL, ORBITER, HEALING = range(11)


class CustomPool:
    def __init__(self, world, slots=16, seed=3):
        self.world, self.pool, self.rng = world, [0] * slots, random.Random(seed)
        self.log = []

    # who it touches
    def enemies_of(self, owner):
        return [p for p in self.world.living() if p is not owner and (owner.team == 'all' or p.team != owner.team)]
    def allies_of(self, owner):
        return [p for p in self.world.living() if p is not owner and owner.team != 'all' and p.team == owner.team]
    def body(self, p): return add(p.position, (0, 1, 0))
    def enemies_near(self, spot, owner, radius): return [p for p in self.enemies_of(owner) if dist(self.body(p), spot) <= radius]
    def allies_near(self, spot, owner, radius): return [p for p in self.allies_of(owner) if dist(self.body(p), spot) <= radius]
    def enemies_along(self, a, b, owner, reach):
        return [p for p in self.enemies_of(owner) if dist(self.body(p), closest_point_on_segment(self.body(p), a, b)) <= reach]
    def allies_along(self, a, b, owner, reach):
        return [p for p in self.allies_of(owner) if dist(self.body(p), closest_point_on_segment(self.body(p), a, b)) <= reach]
    def nearest_enemy(self, spot, owner, rng=40):
        near = sorted(self.enemies_near(spot, owner, rng), key=lambda p: dist(self.body(p), spot))
        return near[0] if near else None

    def damage(self, players, attacker, amount):
        for p in (players if isinstance(players, list) else [players]):
            if p is not None and p.alive:
                p.health -= amount
                self.log.append(('damage', p.name, amount))
    def heal(self, players, healer, amount):
        for p in (players if isinstance(players, list) else [players]):
            if p is not None and p.alive:
                p.health = min(p.max_health, p.health + amount)
                self.log.append(('heal', p.name, amount))

    def free_slot(self):
        for k, s in enumerate(self.pool):
            if count(s) == 0:
                return k
        return -1

    def fire(self, kind, owner, position, velocity, amount=40, radius=2, lifetime=4, target=None, extra=0, gravity=0):
        slot = self.free_slot()
        if slot >= 0:
            now = self.world.time
            self.pool[slot] = [position, velocity, owner, now, target, kind, amount, radius, lifetime, extra, gravity, [], now]
        return slot

    def burst(self, slot):
        work = self.pool[slot]
        self.pool[slot] = 0
        if work[KIND] == HEALING:
            self.heal(self.allies_near(work[POSITION], work[OWNER], max(1.2, work[C_RADIUS])), work[OWNER], work[AMOUNT])
        else:
            self.damage(self.enemies_near(work[POSITION], work[OWNER], max(1.2, work[C_RADIUS])), work[OWNER], work[AMOUNT])
        self.log.append(('burst', work[KIND], work[POSITION]))
        if work[KIND] == CLUSTER:
            for lo, hi in ((0, 90), (90, 180), (180, 270), (270, 360)):
                self.fire(BOUNCING, work[OWNER], add(work[POSITION], (0, 0.4, 0)), mul(direction_from_angles(self.rng.uniform(lo, hi), -45), 8),
                          work[AMOUNT] / 3, max(1.5, work[C_RADIUS] / 2), 2, None, 1, 15)

    def step_flying(self, step=0.05):
        world, now = self.world, self.world.time
        for c in range(len(self.pool)):
            s = self.pool[c]
            if count(s) > 0 and s[LIFETIME] >= 0 and now - s[C_START_TIME] < s[LIFETIME] and s[KIND] != ORBITER and not (
                    s[EXTRA] == 1 and s[KIND] in (STICKY, MINE, GRAVITY_WELL)):
                if s[KIND] == HOMING and not (s[TARGET] is not None and s[TARGET].alive):
                    s[TARGET] = self.nearest_enemy(s[POSITION], s[OWNER], 40)
                work = sub(s[C_VELOCITY], (0, s[C_GRAVITY] * step, 0))
                if s[KIND] == HOMING and s[TARGET] is not None:
                    work = mul(normalize(add(normalize(work), mul(towards(s[POSITION], sub(s[TARGET].eye, (0, 0.3, 0))), s[EXTRA]))), length(work))
                if s[KIND] == BOOMERANG and now - s[C_START_TIME] > s[EXTRA]:
                    work = mul(towards(s[POSITION], sub(s[OWNER].eye, (0, 0.4, 0))), length(work))
                    if dist(s[POSITION], s[OWNER].eye) < 1.5:
                        self.pool[c] = 0
                if count(self.pool[c]) > 0:
                    end = add(s[POSITION], mul(work, step))
                    if not world.in_line_of_sight(s[POSITION], end):
                        hit = world.ray_hit_position(s[POSITION], end)
                        if s[KIND] == BOUNCING and s[EXTRA] > 0:
                            n = world.ray_hit_normal(s[POSITION], end)
                            bounced = sub(work, mul(n, (1 + 0.7) * dot(work, n)))
                            self.pool[c] = [sub(hit, mul(normalize(work), 0.1)), bounced, s[OWNER], s[C_START_TIME], s[TARGET], s[KIND], s[AMOUNT],
                                            s[C_RADIUS], s[LIFETIME], s[EXTRA] - 1, s[C_GRAVITY], s[PLAYERS_HIT], now]
                        elif s[KIND] in (STICKY, MINE, GRAVITY_WELL):
                            self.pool[c] = [sub(hit, mul(normalize(work), 0.1)), ZERO, s[OWNER], now, None, s[KIND], s[AMOUNT], s[C_RADIUS],
                                            s[LIFETIME], 1, 0, ZERO, now]
                        elif s[KIND] == BOOMERANG:
                            s[EXTRA] = now - s[C_START_TIME]
                        else:
                            self.pool[c] = [sub(hit, mul(normalize(work), 0.1)), ZERO, s[OWNER], s[C_START_TIME], s[TARGET], s[KIND], s[AMOUNT],
                                            s[C_RADIUS], -1, s[EXTRA], s[C_GRAVITY], s[PLAYERS_HIT], now]
                    else:
                        moved = [add(s[POSITION], mul(work, step)), work] + s[2:12] + [now]
                        self.pool[c] = moved
                        s = moved
                        a, b = sub(s[POSITION], mul(s[C_VELOCITY], step)), s[POSITION]
                        passed = self.allies_along(a, b, s[OWNER], 0.9) if s[KIND] == HEALING else self.enemies_along(a, b, s[OWNER], 0.9)
                        who = passed[0] if passed else None
                        if who is not None:
                            if s[KIND] in (BOOMERANG, PIERCING):
                                if who not in s[PLAYERS_HIT]:
                                    self.damage(who, s[OWNER], s[AMOUNT])
                                    s[PLAYERS_HIT] = s[PLAYERS_HIT] + [who]
                            elif s[KIND] == STICKY:
                                self.pool[c] = [s[POSITION], ZERO, s[OWNER], now, who, s[KIND], s[AMOUNT], s[C_RADIUS], s[LIFETIME], 1, 0,
                                                sub(s[POSITION], who.position), now]
                            elif s[KIND] == GRAVITY_WELL:
                                self.pool[c] = [s[POSITION], ZERO, s[OWNER], now, None, s[KIND], s[AMOUNT], s[C_RADIUS], s[LIFETIME], 1, 0, ZERO, now]
                            else:
                                s[LIFETIME] = -1

    def step_landed(self, step=0.05):
        now = self.world.time
        for c in range(len(self.pool)):
            s = self.pool[c]
            if count(s) > 0:
                if s[LIFETIME] < 0 or (now - s[C_START_TIME] >= s[LIFETIME] and s[KIND] in (BOUNCING, STICKY, CLUSTER, MINE, GRAVITY_WELL)):
                    self.burst(c)
                elif now - s[C_START_TIME] >= s[LIFETIME]:
                    self.pool[c] = 0
                elif s[KIND] == ORBITER:
                    angle = s[EXTRA] + (now - s[C_START_TIME]) * 200
                    self.pool[c] = [add(sub(s[OWNER].eye, (0, 0.5, 0)), mul(direction_from_angles(angle, 0), s[C_RADIUS])),
                                    mul(direction_from_angles(angle + 90, 0), s[C_RADIUS] * 3.49)] + s[2:10] + [0, s[PLAYERS_HIT], now]
                    s = self.pool[c]
                    self.damage(self.enemies_near(s[POSITION], s[OWNER], 0.9), s[OWNER], s[AMOUNT] * step)
                elif s[EXTRA] == 1 and s[KIND] in (STICKY, MINE, GRAVITY_WELL):
                    if s[KIND] == STICKY and s[TARGET] is not None:
                        s[POSITION] = add(s[TARGET].position, s[PLAYERS_HIT])
                    if s[KIND] == MINE and self.enemies_near(s[POSITION], s[OWNER], s[C_RADIUS] * 0.6):
                        s[LIFETIME] = -1
                    if s[KIND] == GRAVITY_WELL:
                        near = self.enemies_near(s[POSITION], s[OWNER], s[C_RADIUS])
                        if near:
                            pulled = self.rng.choice(near)
                            pulled.pushed = add(pulled.pushed, mul(towards(pulled.position, s[POSITION]), 5))
                        self.damage(near, s[OWNER], s[AMOUNT] * step)

    def run(self, until, step=0.05, on_tick=None):
        next_step = self.world.time
        while self.world.time < until:
            if on_tick:
                on_tick(self.world)
            if self.world.time >= next_step - 1e-9:
                self.step_flying(step)
                self.step_landed(step)
                next_step = self.world.time + step
            self.world.time += TICK


# ---------- scenarios ----------

RESULTS = []


def scenario(name):
    def wrap(fn):
        try:
            problem = fn()
        except Exception as e:  # a crash is a failure too
            problem = f'{type(e).__name__}: {e}'
        RESULTS.append((name, problem))
        return fn
    return wrap


def wall(x0, y0, z0, x1, y1, z1, gone=None):
    return ((min(x0, x1), min(y0, y1), min(z0, z1)), (max(x0, x1), max(y0, y1), max(z0, z1)), gone)


# arc projectiles

@scenario('arc: a shot ends at the wall ahead, at the right moment')
def _():
    me = Player('me', 1, (0, 0, 0))
    w = World([me], [wall(-5, 0, 20, 5, 5, 21)])
    pool = [0] * 4
    slot = fire_arc(pool, w, me, speed=40, gravity=ZERO)
    run_arc(w, pool, 1.0)
    s = pool[slot]
    if s[STATE] != 2: return f'not ended (state {s[STATE]})'
    if abs(s[HIT_POSITION][2] - 20) > 0.05: return f'ended at z={s[HIT_POSITION][2]:.3f}, the wall is at 20'
    if abs(s[END_TIME] - 0.5) > 0.02: return f'end time {s[END_TIME]:.3f}, should be 0.5'
    if s[HIT_PLAYER] is not None: return 'reported a player'


@scenario('arc: a falling shot lands on the floor where its arc meets it')
def _():
    me = Player('me', 1, (0, 0, 0))
    w = World([me])
    pool = [0] * 4
    slot = fire_arc(pool, w, me, speed=20, gravity=(0, -10, 0))
    run_arc(w, pool, 2.0)
    s = pool[slot]
    t = math.sqrt(1.6 / 5)
    if s[STATE] != 2: return 'not ended'
    # the rays are chords of the arc, which a falling arc bends below: a steep landing comes up to ~0.25 m short
    if abs(s[HIT_POSITION][1]) > 0.05 or not -0.25 <= s[HIT_POSITION][2] - 20 * t <= 0.02:
        return f'landed at {tuple(round(v, 2) for v in s[HIT_POSITION])}, expected y 0, z {20 * t:.2f}'


@scenario('arc: a shot hits the player in front of it, not the wall behind')
def _():
    me, them = Player('me', 1, (0, 0, 0)), Player('them', 2, (0, 0, 15))
    w = World([me, them], [wall(-5, 0, 30, 5, 5, 31)])
    pool = [0] * 4
    slot = fire_arc(pool, w, me, speed=40, gravity=ZERO)
    run_arc(w, pool, 1.0)
    s = pool[slot]
    if s[HIT_PLAYER] is not them: return f'hit player {s[HIT_PLAYER]}'
    if abs(s[HIT_POSITION][2] - (15 - them.radius)) > 0.15: return f'hit at z={s[HIT_POSITION][2]:.2f}, their front is {15 - them.radius}'


@scenario('arc: a very fast shot can\'t skip through a player')
def _():
    me, them = Player('me', 1, (0, 0, 0)), Player('them', 2, (0, 0, 30))
    w = World([me, them])
    pool = [0] * 4
    slot = fire_arc(pool, w, me, speed=150, gravity=ZERO)
    run_arc(w, pool, 1.0)
    if pool[slot][HIT_PLAYER] is not them: return f'hit player {pool[slot][HIT_PLAYER]}'


@scenario('arc: the radius decides a near miss (0.2 misses, 0.6 hits)')
def _():
    out = []
    for radius in (0.2, 0.6):
        me, them = Player('me', 1, (0, 0, 0)), Player('them', 2, (0.8, 0, 15))
        w = World([me, them])
        pool = [0] * 4
        slot = fire_arc(pool, w, me, speed=40, gravity=ZERO, radius=radius)
        run_arc(w, pool, 1.0)
        out.append(pool[slot][HIT_PLAYER])
    if out[0] is not None: return 'radius 0.2 hit the player'
    if out[1] is None: return 'radius 0.6 missed the player'


@scenario('arc: a wall that goes away before the shot gets there doesn\'t stop it')
def _():
    me = Player('me', 1, (0, 0, 0))
    w = World([me], [wall(-5, 0, 10, 5, 5, 11, gone=0.3), wall(-5, 0, 30, 5, 5, 31)])
    pool = [0] * 4
    slot = fire_arc(pool, w, me, speed=20, gravity=ZERO)
    run_arc(w, pool, 2.0)
    s = pool[slot]
    if s[STATE] != 2: return 'not ended'
    if abs(s[HIT_POSITION][2] - 30) > 0.1: return f'ended at z={s[HIT_POSITION][2]:.2f}, the wall still there is at 30'


@scenario('arc: a big projectile stops when its edge meets a wall beside its path; a small one flies past')
def _():
    ends = []
    for radius in (1.5, 0.2):
        me = Player('me', 1, (0, 0, 0))
        w = World([me], [wall(1.2, 0, 8, 3, 5, 12)])
        pool = [0] * 4
        slot = fire_arc(pool, w, me, speed=20, gravity=ZERO, radius=radius, lifetime=1.5)
        run_arc(w, pool, 2.0)
        ends.append(pool[slot][HIT_POSITION][2])
    if not ends[0] < 12: return f'the big one went on to z={ends[0]:.1f}'
    if not ends[1] > 25: return f'the small one stopped at z={ends[1]:.1f}'


@scenario('arc: with nothing in the way it ends when its life runs out, on its arc')
def _():
    me = Player('me', 1, (0, 10, 0))
    w = World([me])
    pool = [0] * 4
    slot = fire_arc(pool, w, me, speed=10, gravity=ZERO, lifetime=1)
    run_arc(w, pool, 1.5)
    s = pool[slot]
    if s[STATE] != 2: return 'not ended'
    if dist(s[HIT_POSITION], (0, 11.6, 10)) > 0.05: return f'ended at {s[HIT_POSITION]}'


@scenario('arc: EndArcProjectile ends it where it is, with no player')
def _():
    me = Player('me', 1, (0, 0, 0))
    w = World([me])
    pool = [0] * 4
    slot = fire_arc(pool, w, me, speed=10, gravity=ZERO)
    run_arc(w, pool, 0.3)
    end_arc(pool, slot, w.time)
    s = pool[slot]
    if s[STATE] != 2 or s[HIT_PLAYER] is not None: return 'not ended cleanly'
    if abs(s[HIT_POSITION][2] - 10 * w.time) > 0.01: return f'ended at z={s[HIT_POSITION][2]:.2f}'


@scenario('arc: a full pool fires nothing, and ended slots come back (at once when removed, a second later if not)')
def _():
    me = Player('me', 1, (0, 0, 0))
    w = World([me])
    pool = [0] * 2
    a, b = fire_arc(pool, w, me, gravity=ZERO, lifetime=0.2), fire_arc(pool, w, me, gravity=ZERO, lifetime=5)
    if fire_arc(pool, w, me) != -1: return 'fired into a full pool'
    run_arc(w, pool, 0.5)
    if first_ended_arc(pool) != a: return 'the ended one isn\'t first ended'
    if free_arc_slot(pool, w.time) != -1: return 'an ended slot was free right away'
    run_arc(w, pool, 1.3)
    if free_arc_slot(pool, w.time) != a: return 'an ended slot wasn\'t free a second later'
    pool[a] = 0
    if first_ended_arc(pool) != -1: return 'a removed slot still counts as ended'


@scenario('arc: steps at uneven intervals still stop every shot at the first wall')
def _():
    rng = random.Random(11)
    for k in range(25):
        z = rng.uniform(4, 40)
        me = Player('me', 1, (0, 0, 0))
        w = World([me], [wall(-5, 0, z, 5, 5, z + 0.3)])
        pool = [0] * 2
        slot = fire_arc(pool, w, me, speed=rng.uniform(15, 80), gravity=ZERO)
        run_arc(w, pool, 3.5, jitter=(0.02, 0.2))
        s = pool[slot]
        if s[STATE] != 2 or abs(s[HIT_POSITION][2] - z) > 0.05:
            return f'shot {k}: wall at {z:.2f}, ended at {s[HIT_POSITION][2]:.2f} (state {s[STATE]})'


@scenario('arc: in free-for-all a shot can\'t hit its own shooter')
def _():
    me, them = Player('me', 'all', (0, 0, 0)), Player('them', 'all', (0, 0, 20))
    w = World([me, them])
    pool = [0] * 2
    slot = fire_arc(pool, w, me, speed=30, gravity=ZERO, radius=0.6)
    if me in pool[slot][TARGETS]: return 'the shooter is a target'
    run_arc(w, pool, 1.5)
    if pool[slot][HIT_PLAYER] is not them: return f'hit {pool[slot][HIT_PLAYER]}'


# custom projectiles

def team_world(walls=()):
    me = Player('me', 1, (0, 0, 0))
    return me, World([me], walls)


@scenario('custom: a straight shot hits the enemy in its path, then bursts')
def _():
    me, w = team_world()
    them = Player('them', 2, (0, 0, 12)); w.players.append(them)
    p = CustomPool(w)
    p.fire(STRAIGHT, me, add(me.eye, (0, 0, 0.6)), (0, 0, 30), 40, 2)
    p.run(1.5)
    if them.health != 160: return f'their health is {them.health}, expected 160'
    if any(count(s) for s in p.pool): return 'the slot wasn\'t freed'


@scenario('custom: a straight shot into a wall bursts there and hurts nobody far away')
def _():
    me, w = team_world([wall(-5, 0, 10, 5, 5, 11)])
    them = Player('them', 2, (0, 0, 20)); w.players.append(them)
    p = CustomPool(w)
    p.fire(STRAIGHT, me, add(me.eye, (0, 0, 0.6)), (0, 0, 30))
    p.run(1.0)
    bursts = [e for e in p.log if e[0] == 'burst']
    if not bursts: return 'no burst'
    if abs(bursts[0][2][2] - 9.9) > 0.05: return f'burst at z={bursts[0][2][2]:.2f}, the wall is at 10'
    if them.health != 200: return 'hurt the far enemy'


@scenario('custom: a homing missile turns to a new target when its own dies')
def _():
    me, w = team_world()
    first, second = Player('first', 2, (0, 0, 25)), Player('second', 2, (8, 0, 18))
    w.players += [first, second]
    p = CustomPool(w)
    p.fire(HOMING, me, add(me.eye, (0, 0, 0.6)), (0, 0, 14), 50, 2, 6, first, 0.3, 0)
    def kill_first(world):
        if abs(world.time - 0.3) < TICK / 2:
            first.health = 0
    p.run(4.0, on_tick=kill_first)
    if second.health >= 200: return 'it never hit the second target'


@scenario('custom: a bouncing grenade bounces off a wall and still goes off at its fuse')
def _():
    me, w = team_world([wall(-5, 0, 8, 5, 5, 9)])
    p = CustomPool(w)
    slot = p.fire(BOUNCING, me, add(me.eye, (0, 0, 0.6)), (0, 3, 20), 60, 3, 4, None, 3, 15)
    turned = []
    def watch(world):
        s = p.pool[slot]
        if count(s) and s[C_VELOCITY][2] < 0 and not turned:
            turned.append(s[EXTRA])
    p.run(4.5, on_tick=watch)
    if not turned: return 'it never bounced back'
    if turned[0] != 2: return f'bounces left after the first bounce: {turned[0]}'
    if not [e for e in p.log if e[0] == 'burst']: return 'it never went off'


@scenario('custom: a boomerang comes back to its thrower and hurts a passed enemy once')
def _():
    me, w = team_world()
    them = Player('them', 2, (0, 0, 8)); w.players.append(them)
    p = CustomPool(w)
    slot = p.fire(BOOMERANG, me, add(me.eye, (0, 0, 0.6)), (0, 0, 22), 40, 0, 0.8 * 4, None, 0.8, 0)
    p.run(3.0)
    if count(p.pool[slot]): return 'it never came back'
    if them.health != 160: return f'their health is {them.health} (hit {(200 - them.health) / 40:.0f} times)'


@scenario('custom: a sticky bomb sticks to a wall and goes off after its fuse')
def _():
    me, w = team_world([wall(-5, 0, 6, 5, 5, 7)])
    them = Player('them', 2, (1, 0, 4.5)); w.players.append(them)
    p = CustomPool(w)
    slot = p.fire(STICKY, me, add(me.eye, (0, 0, 0.6)), (0, 0, 28), 90, 3, 1.5, None, 0, 6)
    p.run(0.5)
    s = p.pool[slot]
    if not count(s) or s[EXTRA] != 1 or s[C_VELOCITY] != ZERO: return 'it didn\'t stick'
    p.run(2.5)
    if them.health != 110: return f'their health is {them.health}, expected 110'


@scenario('custom: a sticky bomb stuck to a player rides along with them')
def _():
    me, w = team_world()
    them = Player('them', 2, (0, 0, 6)); w.players.append(them)
    p = CustomPool(w)
    slot = p.fire(STICKY, me, add(me.eye, (0, 0, 0.6)), (0, 0, 28), 90, 3, 1.5, None, 0, 0)
    p.run(0.5)
    if p.pool[slot][TARGET] is not them: return 'it didn\'t stick to them'
    offset = sub(p.pool[slot][POSITION], them.position)
    them.position = (4, 0, 9)
    p.run(0.6)
    if dist(sub(p.pool[slot][POSITION], them.position), offset) > 0.01: return 'it didn\'t follow them'


@scenario('custom: a cluster bomb bursts into 4 bouncing bomblets')
def _():
    me, w = team_world()
    p = CustomPool(w)
    p.fire(CLUSTER, me, add(me.eye, (0, 0, 0.6)), (0, 2, 24), 50, 3, 0.5, None, 0, 9.8)
    p.run(0.6)
    bomblets = [s for s in p.pool if count(s) and s[KIND] == BOUNCING]
    if len(bomblets) != 4: return f'{len(bomblets)} bomblets'


@scenario('custom: a piercing shot hurts each enemy in line once and stops at the wall')
def _():
    me, w = team_world([wall(-5, 0, 20, 5, 5, 21)])
    a, b = Player('a', 2, (0, 0, 6)), Player('b', 2, (0, 0, 12))
    w.players += [a, b]
    p = CustomPool(w)
    p.fire(PIERCING, me, add(me.eye, (0, 0, 0.6)), (0, 0, 40), 55, 0, 1.5, None, 0, 0)
    p.run(1.0)
    if a.health != 145 or b.health != 145: return f'health {a.health} and {b.health}, expected 145 each'
    bursts = [e for e in p.log if e[0] == 'burst']
    if not bursts or abs(bursts[0][2][2] - 19.9) > 0.1: return 'it didn\'t stop at the wall'


@scenario('custom: a mine lands and goes off when an enemy comes near')
def _():
    me, w = team_world()
    them = Player('them', 2, (0, 0, 30)); w.players.append(them)
    p = CustomPool(w)
    slot = p.fire(MINE, me, add(me.eye, (0, 0, 0.6)), (0, 4, 12), 100, 3.5, 30, None, 0, 15)
    p.run(2.0)
    if not count(p.pool[slot]) or p.pool[slot][EXTRA] != 1: return 'it didn\'t land'
    spot = p.pool[slot][POSITION]
    them.position = (spot[0] + 1, 0, spot[2])
    p.run(2.5)
    if them.health != 100: return f'their health is {them.health}, expected 100'


@scenario('custom: a gravity well opens where it lands, pulls enemies in and hurts them')
def _():
    me, w = team_world()
    them = Player('them', 2, (2, 0, 10)); w.players.append(them)
    p = CustomPool(w)
    p.fire(GRAVITY_WELL, me, add(me.eye, (0, 0, 0.6)), (0, 0, 20), 20, 6, 3, None, 0, 6)
    p.run(4.5)
    if them.pushed == ZERO: return 'it never pulled them'
    if them.health >= 200: return 'it never hurt them'


@scenario('custom: orbiting blades circle their owner, hurt a close enemy, then fade')
def _():
    me, w = team_world()
    them = Player('them', 2, (0, 0, 1.6)); w.players.append(them)
    p = CustomPool(w)
    for k in range(3):
        p.fire(ORBITER, me, me.eye, ZERO, 60, 2, 2, None, k * 120, 0)
    p.run(1.0)
    distances = [dist(s[POSITION], sub(me.eye, (0, 0.5, 0))) for s in p.pool if count(s)]
    if not distances or any(abs(d - 2) > 0.01 for d in distances): return f'not on a circle of 2: {distances}'
    p.run(2.5)
    if them.health >= 200: return 'they were never hurt'
    if any(count(s) for s in p.pool): return 'the blades didn\'t fade'


@scenario('custom: a healing orb heals the teammate it touches')
def _():
    me, w = team_world()
    friend = Player('friend', 1, (0, 0, 10)); w.players.append(friend)
    friend.health = 100
    p = CustomPool(w)
    p.fire(HEALING, me, add(me.eye, (0, 0, 0.6)), (0, 0, 22), 60, 3, 4, None, 0, 0)
    p.run(1.5)
    if friend.health != 160: return f'their health is {friend.health}, expected 160'


@scenario('custom: a full pool fires nothing')
def _():
    me, w = team_world()
    p = CustomPool(w, slots=2)
    p.fire(STRAIGHT, me, me.eye, (0, 0, 1)); p.fire(STRAIGHT, me, me.eye, (0, 0, 1))
    if p.fire(STRAIGHT, me, me.eye, (0, 0, 1)) != -1: return 'fired into a full pool'


if __name__ == '__main__':
    failed = [r for r in RESULTS if r[1]]
    for name, problem in RESULTS:
        print(('FAIL  ' if problem else 'ok    ') + name + (f'\n        {problem}' if problem else ''))
    print(f'{len(RESULTS) - len(failed)} of {len(RESULTS)} scenarios passed')
    sys.exit(1 if failed else 0)
