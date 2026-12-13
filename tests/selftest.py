"""Writes two test modes that check the library inside Overwatch itself:
    tests/self-test.ostw   the deterministic macros, checked against values worked out here
    tests/game-test.ostw   both projectile pools, fired at a dummy bot and at the floor
    python3 tests/selftest.py          (then compile each from inside tests/ with ../tools/compile.sh and paste it into a custom game)

The HUD shows how many checks passed and lists the first failures; every failure also goes to the Workshop Inspector
with the value Overwatch gave. In the self-test each check is an OSTW expression and the value it should have. Every
number in a check becomes (number + Zero), and every Forward(), Left()... becomes (Forward() + ZeroVector), with Zero
and ZeroVector set while the game runs, because OSTW works constant expressions out itself when it compiles: a check
would test OSTW instead of Overwatch (and OSTW 3.4 gets HorizontalAngleFromDirection(Forward()) wrong). In the game test
each check fires real projectiles and compares what happens with outcomes worked out from where things are.
"""
import math, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(LIB, 'compression'))
import encode_base1024 as B


class V:
    """An expected vector."""
    def __init__(self, x, y, z):
        self.x, self.y, self.z = x, y, z


def length(x, y, z):
    return math.sqrt(x * x + y * y + z * z)


# ---------- the checks: (group, expression, expected[, tolerance]) ----------

CASES = [
    ('core', 'AnyValue(5)', 5),
    ('core', 'ValueOrFallback(0, 7)', 7),
    ('core', 'ValueOrFallback(3, 7)', 3),
    ('core', 'IsVector(Vector(1, 2, 3))', True),
    ('core', 'IsVector(4)', False),

    ('math', 'Clamp(7, 0, 5)', 5),
    ('math', 'Clamp(-2, 0, 5)', 0),
    ('math', 'Clamp(3, 0, 5)', 3),
    ('math', 'Clamp01(1.4)', 1),
    ('math', 'Clamp01(-0.2)', 0),
    ('math', 'Lerp(0, 10, 0.25)', 2.5),
    ('math', 'InverseLerp(10, 20, 15)', 0.5),
    ('math', 'Remap(5, 0, 10, 100, 200)', 150),
    ('math', 'RemapClamped(15, 0, 10, 100, 200)', 200),
    ('math', 'RemapClamped(-5, 0, 10, 200, 100)', 200),
    ('math', 'IsBetween(5, 1, 10)', True),
    ('math', 'IsBetween(11, 1, 10)', False),
    ('math', 'IsApproximately(1.005, 1)', True),
    ('math', 'IsApproximately(1.02, 1)', False),
    ('math', 'MovedTowards(0, 10, 3)', 3),
    ('math', 'MovedTowards(10, 0, 3)', 7),
    ('math', 'MovedTowards(5, 6, 3)', 6),
    ('math', 'RoundDown(7.6)', 7),
    ('math', 'RoundDown(-7.6)', -8),
    ('math', 'RoundUp(7.2)', 8),
    ('math', 'RoundUp(-7.2)', -7),
    ('math', 'RoundToNearest(7.4)', 7),
    ('math', 'RoundToNearest(7.6)', 8),
    ('math', 'PowerOfTen(3)', 1000),
    ('math', 'RoundToDecimals(3.14159, 2)', 3.14),
    ('math', 'RoundToMultiple(7.3, 0.5)', 7.5),
    ('math', 'PositiveModulo(-1, 3)', 2),
    ('math', 'PositiveModulo(7, 3)', 1),
    ('math', 'WrappedBetween(12, 0, 10)', 2),
    ('math', 'WrappedBetween(-1, 0, 10)', 9),
    ('math', 'NextIndex(4, 5)', 0),
    ('math', 'PreviousIndex(0, 5)', 4),
    ('math', 'PingPong(0.5, 2)', 0.5),
    ('math', 'PingPong(3.5, 2)', 0.5),
    ('math', 'Sign(-3)', -1),
    ('math', 'Sign(0)', 0),
    ('math', 'Sign(2.5)', 1),
    ('math', 'Square(-3)', 9),
    ('math', 'Cube(-2)', -8),
    ('math', 'Hypotenuse(3, 4)', 5),
    ('math', 'AverageOf(4, 9)', 6.5),
    ('math', 'Min3(5, 2, 8)', 2),
    ('math', 'Max3(5, 2, 8)', 8),
    ('math', 'AsPercentOf(3, 12)', 25),
    ('math', 'IsEven(4)', True),
    ('math', 'IsEven(-4)', True),
    ('math', 'IsOdd(7)', True),
    ('math', 'IsOdd(-3)', True),
    ('math', 'DegreesToRadians(180)', math.pi),
    ('math', 'RadiansToDegrees(3.14159265)', 180),
    ('math', 'Quotient(17, 5)', 3),
    ('math', 'PercentOf(200, 15)', 30),
    ('math', 'Exp(2)', math.e ** 2, 0.01),
    ('math', 'NaturalLog(10)', math.log(10), 0.01),
    ('math', 'RoughNaturalLog(10)', math.log(10), 0.02),
    ('math', 'PreciseNaturalLog(10)', math.log(10), 0.01),
    ('math', 'Logarithm(1000)', 3, 0.01),
    ('math', 'Logarithm(8, 2)', 3, 0.01),
    ('math', 'SmoothStep(0.5)', 0.5),
    ('math', 'SmoothStep(0.25)', 0.15625),
    ('math', 'EaseIn(0.5)', 0.25),
    ('math', 'EaseOut(0.5)', 0.75),
    ('math', 'EaseInOut(0.25)', (1 - math.cos(math.radians(45))) / 2),
    ('math', 'EaseOutBack(0.5)', 1 + 2.70158 * (-0.5) ** 3 + 1.70158 * 0.25),
    ('math', 'EaseOutBack(1)', 1),
    ('math', 'EulersNumber', math.e),

    ('random', 'RandomChance(100)', True),
    ('random', 'RandomChance(0)', False),
    ('random', 'RandomIntegerExcept(1, 3, 2) != 2', True),
    ('random', 'IsBetween(RandomIntegerExcept(1, 3, 2), 1, 3)', True),
    ('random', 'FlatDistanceBetween(RandomPointInCircle(Vector(0, 0, 0), 5), Vector(0, 0, 0)) <= 5.001', True),
    ('random', 'FlatDistanceBetween(RandomPointOnCircle(Vector(0, 0, 0), 5), Vector(0, 0, 0))', 5),
    ('random', 'IsBetween(FlatDistanceBetween(RandomPointInRing(Vector(0, 0, 0), 2, 4), Vector(0, 0, 0)), 1.999, 4.001)', True),
    ('random', 'DistanceBetween(RandomPointInSphere(Vector(0, 0, 0), 3), Vector(0, 0, 0)) <= 3.001', True),
    ('random', 'IsInsideBox(RandomPointInBox(Vector(0, 0, 0), Vector(2, 2, 2)), Vector(0, 0, 0), Vector(2, 2, 2))', True),
    ('random', 'MagnitudeOf(RandomDirection())', 1),
    ('random', 'YOf(RandomFlatDirection())', 0),
    ('random', 'AngleBetweenDirections(RandomDirectionNear(Forward(), 10), Forward()) <= 15', True),
    ('random', 'RandomWeightedIndex([0, 5, 0])', 1),
    ('random', 'RandomWeightedValue(["a", "b", "c"], [0, 0, 3])', 'c'),

    ('time', 'SecondsSince(TotalTimeElapsed() - 5)', 5),
    ('time', 'SecondsUntil(TotalTimeElapsed() + 3)', 3),
    ('time', 'HasPassed(TotalTimeElapsed() - 1)', True),
    ('time', 'IsCooldownReady(TotalTimeElapsed() - 2, 5)', False),
    ('time', 'CooldownLeft(TotalTimeElapsed() - 2, 5)', 3),
    ('time', 'CooldownCharge(TotalTimeElapsed() - 2, 8)', 0.25),
    ('time', 'TimeProgress(TotalTimeElapsed() - 1, 4)', 0.25),
    ('time', 'TimeRemaining(TotalTimeElapsed() - 1, 4)', 0.75),
    ('time', 'TicksSince(TotalTimeElapsed() - 7, 2)', 3),

    ('arrays', 'IsArrayEmpty([])', True),
    ('arrays', 'IsArrayEmpty([1])', False),
    ('arrays', 'LastIndexOf([4, 5, 6])', 2),
    ('arrays', 'WrappedValueInArray([10, 20, 30], 4)', 20),
    ('arrays', 'WrappedValueInArray([10, 20, 30], -1)', 30),
    ('arrays', 'FirstValuesOf([1, 2, 3, 4], 2)', [1, 2]),
    ('arrays', 'LastValuesOf([1, 2, 3, 4], 2)', [3, 4]),
    ('arrays', 'IndexArray(4)', [0, 1, 2, 3]),
    ('arrays', 'NextValueInArray([5, 6, 7], 7)', 5),
    ('arrays', 'PreviousValueInArray([5, 6, 7], 5)', 7),
    ('arrays', 'MaxInArray([3, 9, 4])', 9),
    ('arrays', 'MinInArray([3, 9, 4])', 3),
    ('arrays', 'CountOfValue([1, 2, 1, 1], 1)', 3),
    ('arrays', 'UniqueValuesOf([1, 2, 1, 3, 2])', [1, 2, 3]),
    ('arrays', 'ValuesInBoth([1, 2, 3, 4], [2, 4, 6])', [2, 4]),
    ('arrays', 'ValuesNotIn([1, 2, 3, 4], [2, 4])', [1, 3]),
    ('arrays', 'ArrayContainsAll([1, 2, 3], [3, 1])', True),
    ('arrays', 'ArrayContainsAll([1, 2], [2, 5])', False),
    ('arrays', 'ReversedArray([1, 2, 3])', [3, 2, 1]),
    ('arrays', 'RotatedArray([1, 2, 3, 4], 1)', [2, 3, 4, 1]),
    ('arrays', 'ArrayWithoutIndex([5, 6, 7], 1)', [5, 7]),
    ('arrays', 'ArrayWithInsertedValue([1, 2, 4], 2, 3)', [1, 2, 3, 4]),
    ('arrays', 'ArrayWithReplacedValue([1, 2, 3], 0, 9)', [9, 2, 3]),
    ('arrays', 'FirstIndexWhere([4, 7, 9, 12], ArrayElement() > 8)', 2),
    ('arrays', 'CountWhere([4, 7, 9, 12], ArrayElement() % 2 == 0)', 2),

    ('vectors', 'FlatVector(Vector(1, 2, 3))', V(1, 0, 3)),
    ('vectors', 'FlatDistanceBetween(Vector(0, 5, 0), Vector(3, 0, 4))', 5),
    ('vectors', 'FlatDirectionTowards(Vector(0, 0, 0), Vector(0, 9, 5))', V(0, 0, 1)),
    ('vectors', 'HeightDifferenceBetween(Vector(0, 2, 0), Vector(0, 7, 0))', 5),
    ('vectors', 'VectorWithX(Vector(1, 2, 3), 9)', V(9, 2, 3)),
    ('vectors', 'VectorWithY(Vector(1, 2, 3), 9)', V(1, 9, 3)),
    ('vectors', 'VectorWithZ(Vector(1, 2, 3), 9)', V(1, 2, 9)),
    ('vectors', 'MidpointBetween(Vector(0, 0, 0), Vector(4, 2, 6))', V(2, 1, 3)),
    ('vectors', 'LerpVector(Vector(0, 0, 0), Vector(10, 0, 0), 0.3)', V(3, 0, 0)),
    ('vectors', 'VectorMovedTowards(Vector(0, 0, 0), Vector(10, 0, 0), 4)', V(4, 0, 0)),
    ('vectors', 'VectorMovedTowards(Vector(0, 0, 0), Vector(10, 0, 0), 20)', V(10, 0, 0)),
    ('vectors', 'VectorWithLength(Vector(3, 0, 4), 10)', V(6, 0, 8)),
    ('vectors', 'VectorWithMaxLength(Vector(3, 0, 4), 2)', V(1.2, 0, 1.6)),
    ('vectors', 'VectorWithMaxLength(Vector(3, 0, 4), 10)', V(3, 0, 4)),
    ('vectors', 'VectorSnappedToGrid(Vector(1.2, 2.7, -0.4), 0.5)', V(1, 2.5, -0.5)),
    ('vectors', 'YawOf(Forward())', 0),
    ('vectors', 'PitchOf(Forward())', 0),
    ('vectors', 'DirectionFromYaw(0)', V(0, 0, 1)),
    ('vectors', 'AbsoluteValue(XOf(TurnedFlatDirection(Forward(), 90)))', 1),
    ('vectors', 'DirectionFromYaw(YawOf(Vector(3, 0, 4)))', V(0.6, 0, 0.8)),
    ('vectors', 'VectorRotatedAroundUp(Vector(0, 0, 2), 180)', V(0, 0, -2)),
    ('vectors', 'RightOf(Forward())', V(-1, 0, 0)),
    ('vectors', 'LeftOf(Forward())', V(1, 0, 0)),
    ('vectors', 'AngleBetweenDirections(Forward(), Left())', 90),
    ('vectors', 'AngleBetweenDirections(Forward(), Backward())', 180),
    ('vectors', 'ReflectedVector(Vector(1, -1, 0), Up())', V(1, 1, 0)),
    ('vectors', 'VectorProjectedOnto(Vector(3, 4, 0), Left())', V(3, 0, 0)),
    ('vectors', 'VectorProjectedOnPlane(Vector(3, 4, 0), Up())', V(3, 0, 0)),

    ('zones', 'IsInsideCircle(Vector(3, 9, 4), Vector(0, 0, 0), 5)', True),
    ('zones', 'IsInsideCircle(Vector(3, 0, 4.1), Vector(0, 0, 0), 5)', False),
    ('zones', 'IsInsideRing(Vector(4, 0, 0), Vector(0, 0, 0), 3, 5)', True),
    ('zones', 'IsInsideRing(Vector(2, 0, 0), Vector(0, 0, 0), 3, 5)', False),
    ('zones', 'IsInsideSphere(Vector(0, 4, 3), Vector(0, 0, 0), 5)', True),
    ('zones', 'IsInsideSphere(Vector(0, 4, 3.1), Vector(0, 0, 0), 5)', False),
    ('zones', 'IsInsideBox(Vector(1, 1, 1), Vector(0, 0, 0), Vector(2, 2, 2))', True),
    ('zones', 'IsInsideBox(Vector(3, 1, 1), Vector(0, 0, 0), Vector(2, 2, 2))', False),
    ('zones', 'IsInsideCylinder(Vector(1, 1.5, 0), Vector(0, 0, 0), 2, 3)', True),
    ('zones', 'IsInsideCylinder(Vector(1, 4, 0), Vector(0, 0, 0), 2, 3)', False),
    ('zones', 'IsInsideCorridor(Vector(5, 0, 1), Vector(0, 0, 0), Vector(10, 0, 0), 1.5)', True),
    ('zones', 'IsInsideCorridor(Vector(5, 0, 2), Vector(0, 0, 0), Vector(10, 0, 0), 1.5)', False),
    ('zones', 'ClosestPointOnSegment(Vector(5, 3, 0), Vector(0, 0, 0), Vector(10, 0, 0))', V(5, 0, 0)),
    ('zones', 'ClosestPointOnSegment(Vector(15, 3, 0), Vector(0, 0, 0), Vector(10, 0, 0))', V(10, 0, 0)),
    ('zones', 'DistanceToSegment(Vector(5, 3, 0), Vector(0, 0, 0), Vector(10, 0, 0))', 3),
    ('zones', 'ClampedInsideBox(Vector(5, -1, 1), Vector(0, 0, 0), Vector(2, 2, 2))', V(2, 0, 1)),
    ('zones', 'ClampedInsideCircle(Vector(10, 2, 0), Vector(0, 0, 0), 5)', V(5, 2, 0)),

    ('paths', 'PointOnArc(Vector(0, 0, 0), Vector(10, 0, 0), 4, 0.5)', V(5, 4, 0)),
    ('paths', 'PointOnBezier(Vector(0, 0, 0), Vector(5, 10, 0), Vector(10, 0, 0), 0.5)', V(5, 5, 0)),
    ('paths', 'PointOnCubicBezier(Vector(0, 0, 0), Vector(0, 10, 0), Vector(10, 10, 0), Vector(10, 0, 0), 0.5)', V(5, 7.5, 0)),
    ('paths', 'PointOnCircle(Vector(0, 0, 0), 2, 0)', V(0, 0, 2)),
    ('paths', 'SpotSpreadAround(Vector(0, 0, 0), 0, 4, 3)', V(0, 0, 3)),
    ('paths', 'SpotInGrid(Vector(0, 0, 0), 4, 3, 2)', V(0, 0, 2)),
    ('paths', 'RailSegmentAt([0, 5, 12], 7)', 1),
    ('paths', 'RailLength([0, 5, 12])', 12),
    ('paths', 'RailProgressAt([0, 5, 12], 6)', 0.5),
    ('paths', 'PointOnRail([Vector(0, 0, 0), Vector(5, 0, 0), Vector(5, 0, 7)], [0, 5, 12], 8)', V(5, 0, 3)),
    ('paths', 'RailDirectionAt([Vector(0, 0, 0), Vector(5, 0, 0), Vector(5, 0, 7)], [0, 5, 12], 8)', V(0, 0, 1)),

    ('grid', 'CellIndex(2, 3, 5)', 17),
    ('grid', 'ColumnOfCell(17, 5)', 2),
    ('grid', 'RowOfCell(17, 5)', 3),
    ('grid', 'IsInsideGrid(4, 0, 5, 5)', True),
    ('grid', 'IsInsideGrid(5, 0, 5, 5)', False),
    ('grid', 'IsInsideGrid(-1, 2, 5, 5)', False),
    ('grid', 'CellValue([0, 1, 2, 3, 4, 5], 1, 1, 3)', 4),
    ('grid', 'BoardRow([0, 1, 2, 3, 4, 5], 1, 3)', [3, 4, 5]),
    ('grid', 'IsLineOf([1, 1, 1, 0, 2, 0, 0, 0, 2], 3, 3, 0, 0, 1, 0, 3, 1)', True),
    ('grid', 'IsLineOf([1, 1, 1, 0, 2, 0, 0, 0, 2], 3, 3, 0, 0, 1, 1, 3, 1)', False),
    ('grid', 'IsRowFull([1, 1, 1, 0, 1, 0], 0, 3)', True),
    ('grid', 'IsRowFull([1, 1, 1, 0, 1, 0], 1, 3)', False),
    ('grid', 'CellPosition(Vector(0, 0, 0), 2, 3, 1.5, Left())', V(3, 4.5, 0)),
    ('grid', 'CellAtPosition(Vector(0, 0, 0), Vector(3, 4.5, 0), 1.5, Left())', V(2, 3, 0)),
    ('grid', 'RotatedPieceOffset(Vector(1, 2, 0), 1)', V(-2, 1, 0)),
    ('grid', 'RotatedPieceOffset(Vector(1, 2, 0), 2)', V(-1, -2, 0)),
    ('grid', 'RotatedPieceOffset(Vector(1, 2, 0), 4)', V(1, 2, 0)),

    ('bits', 'BitValue(5)', 32),
    ('bits', 'IsBitOn(5, 0)', True),
    ('bits', 'IsBitOn(5, 1)', False),
    ('bits', 'IsBitOn(5, 2)', True),
    ('bits', 'WithBitOn(5, 1)', 7),
    ('bits', 'WithBitOff(5, 2)', 1),
    ('bits', 'WithBitFlipped(5, 0)', 4),
    ('bits', 'WithBit(0, 3, true)', 8),
    ('bits', 'NumberOfBitsOn(13)', 3),
    ('bits', 'BitsToBooleans(5, 4)', [True, False, True, False]),
    ('bits', 'BitsFromBooleans([true, false, true, true])', 13),
    ('bits', 'BitField(675, 1, 4)', 10),
    ('bits', 'WithBitField(675, 1, 4, 5)', 595),
    ('bits', 'PackedNumbers([3, 10, 2, 0, 0, 0], 4)', 675),
    ('bits', 'UnpackedNumbers(675, 3, 4)', [3, 10, 2]),

    ('text', 'TimeText(75)', '1:15'),
    ('text', 'TimeText(9)', '0:09'),
    ('text', 'CountdownText(74.2)', '1:15'),
    ('text', 'StopwatchText(75.5)', '1:15.5'),
    ('text', 'SignedText(3)', '+3'),
    ('text', 'SignedText(-2)', '-2'),
    ('text', 'ScoreToParText(0)', 'E'),
    ('text', 'ScoreToParText(2)', '+2'),
    ('text', 'ZeroPaddedText(7, 3)', '007'),
    ('text', 'ZeroPaddedText(42)', '42'),
    ('text', 'DecimalText(3.14159, 2)', '3.14'),
    ('text', 'DecimalText(-2.5, 1)', '-2.5'),
    ('text', 'DecimalText(7, 2)', '7.00'),
    ('text', 'PluralText(1, "apple", "apples")', '1 apple'),
    ('text', 'PluralText(3, "apple", "apples")', '3 apples'),
    ('text', 'OrdinalText(1)', '1st'),
    ('text', 'OrdinalText(2)', '2nd'),
    ('text', 'OrdinalText(3)', '3rd'),
    ('text', 'OrdinalText(4)', '4th'),
    ('text', 'OrdinalText(11)', '11th'),
    ('text', 'OrdinalText(12)', '12th'),
    ('text', 'OrdinalText(13)', '13th'),
    ('text', 'OrdinalText(21)', '21st'),
    ('text', 'OrdinalText(22)', '22nd'),
    ('text', 'OrdinalText(111)', '111th'),
    ('text', 'PercentText(0.256)', '26%'),
    ('text', 'OutOfText(3, 5)', '3/5'),
    ('text', 'MetersText(12.4)', '12m'),
    ('text', 'SpeedText(12)', '12 m/s'),
    ('text', 'CooldownReadyText(0)', 'Ready'),
    ('text', 'CooldownReadyText(2.5)', '2.5s'),
    ('text', 'HexDigitText(255, 16)', 'F'),
    ('text', 'HexText(255)', 'FF'),
    ('text', 'HexText(10)', '0A'),
    ('text', 'HexText(4095, 3)', 'FFF'),
    ('text', 'HexCharValue("1F", 0)', 15),
    ('text', 'HexToNumber("FF")', 255),
    ('text', 'HexToNumber("1a2")', 418),
    ('text', 'StringReplaceTwo("a-b_c", "-", "+", "_", "=")', 'a+b=c'),
    ('text', 'OnOffText(true)', 'ON'),
    ('text', 'YesNoText(false)', 'No'),
    ('text', 'BarText(0.5, 4)', '||..'),
    ('text', 'BarText(1, 3)', '|||'),
    ('text', 'PadRightText("ab", 4)', 'ab  '),
    ('text', 'PadLeftText("ab", 4)', '  ab'),
    ('text', 'CenteredText("ab", 6)', '  ab  '),
    ('text', 'TwoLinesText("a", "b")', 'a\nb'),
    ('text', 'ListText(["a", "b", "c"])', 'a\nb\nc'),
    ('text', 'ThousandsText(1250)', '1,250'),
    ('text', 'ThousandsText(1050)', '1,050'),
    ('text', 'ThousandsText(999)', '999'),
    ('text', 'ShortNumberText(2000)', '2k'),
    ('text', 'ShortNumberText(5000000)', '5M'),
    ('text', 'ShortNumberText(999)', '999'),
    ('text', 'HoursMinutesSecondsText(3725)', '1:02:05'),
    ('text', 'RankLineText(1, "Ann", 30)', '1. Ann  30'),

    ('ballistics', 'TravelTime(30, 15)', 2),
    ('ballistics', 'DropCompensation(20, 10, 9.8)', 19.6),
    ('ballistics', 'ApexHeight(10, 9.8)', 100 / 19.6),
    ('ballistics', 'ThrownPositionAt(Vector(0, 0, 0), Vector(0, 10, 5), 10, 1)', V(0, 5, 5)),
    ('ballistics', 'ThrownPositionWithWind(Vector(0, 0, 0), Vector(0, 10, 5), 10, Vector(2, 0, 0), 2)', V(4, 0, 10)),
    ('ballistics', 'LaunchSpeedForRange(20, 10, 45)', math.sqrt(200)),
    ('ballistics', 'LowLaunchAngleForRange(10, 10, 9.8)', math.degrees(math.asin(0.98)) / 2),
    ('ballistics', 'HighLaunchAngleForRange(10, 10, 9.8)', 90 - math.degrees(math.asin(0.98)) / 2),
    ('ballistics', 'FlightTime(10, 30, 9.8)', 2 * 10 * 0.5 / 9.8),

    ('collisions', 'BouncedVelocity(Vector(3, -4, 0), Up(), 1)', V(3, 4, 0)),
    ('collisions', 'BouncedVelocity(Vector(3, -4, 0), Up(), 0.5)', V(3, 2, 0)),
    ('collisions', 'BouncedVelocityWithFriction(Vector(3, -4, 0), Up(), 0.5, 0.1)', V(2.7, 2, 0)),
    ('collisions', 'AreBallsTouching(Vector(0, 0, 0), Vector(3, 0, 0), 1, 2)', True),
    ('collisions', 'AreBallsTouching(Vector(0, 0, 0), Vector(3.1, 0, 0), 1, 2)', False),
    ('collisions', 'AreApproaching(Vector(0, 0, 0), Vector(1, 0, 0), Vector(5, 0, 0), Vector(0, 0, 0))', True),
    ('collisions', 'VelocityAfterCollision(Vector(0, 0, 0), Vector(2, 0, 0), Vector(1, 0, 0), Vector(0, 0, 0), 1)', V(0, 0, 0)),
    ('collisions', 'PushedApartPosition(Vector(0, 0, 0), Vector(1, 0, 0), 1, 1)', V(-0.5, 0, 0)),
    ('collisions', 'SideOfLine(Vector(0, 0, 0), Vector(0, 0, 1), Vector(1, 0, 0))', -1),
    ('collisions', 'HasCrossedLine(Vector(-1, 0, 0.5), Vector(1, 0, 0.5), Vector(0, 0, 0), Vector(0, 0, 1))', True),
    ('collisions', 'HasDroppedBelow(Vector(0, 3, 0), Vector(0, 1, 0), 2)', True),
    ('collisions', 'HasGoneThroughHoop(Vector(0, 3, 0), Vector(0.2, 1.9, 0), Vector(0, 2, 0), 0.5)', True),
    ('collisions', 'DeflectedVelocity(Vector(3, 4, 0), Left(), 2)', V(10, 0, 0)),

    ('filters', 'SmoothedValue(0, 10, 0.2)', 2),
    ('filters', 'SmoothedValueOverTime(0, 10, 1, 1)', 10 * (1 - math.exp(-1))),
    ('filters', 'TrackPrediction([Vector(0, 0, 0), Vector(1, 0, 0), Vector(0, 2, 0)], 2)', V(2, 4, 0)),
    ('filters', 'HysteresisState(false, 5, 6, 2)', False),
    ('filters', 'HysteresisState(true, 5, 6, 2)', True),
    ('filters', 'WithDeadZone(0.05, 0.1)', 0),
    ('filters', 'WithDeadZone(0.5, 0.1)', 0.5),
    ('filters', 'MedianOf3(5, 1, 3)', 3),
    ('filters', 'RateLimitedValue(0, 10, 3)', 3),
    ('filters', 'AverageOfReadings([2, 4, 6])', 4),


    ('inventory', 'InventoryHas([1, 2], 2)', True),
    ('inventory', 'InventoryCountOf([1, 2, 1], 1)', 2),
    ('inventory', 'IsInventoryFull([1, 2, 3], 3)', True),
    ('inventory', 'InventorySpaceLeft([1], 4)', 3),
    ('inventory', 'NextInventorySlot([1, 2, 3], 2)', 0),
    ('inventory', 'PreviousInventorySlot([1, 2, 3], 0)', 2),
    ('inventory', 'StackCount([1, 2, 3], [5, 2, 8], 2)', 2),
    ('inventory', 'StackCount([1, 2, 3], [5, 2, 8], 9)', 0),

    ('projectiles', 'ArcPosition(Vector(0, 0, 0), Vector(0, 10, 0), Vector(0, -10, 0), 1)', V(0, 5, 0)),
    ('projectiles', 'NewArcProjectilePool(3)', [0, 0, 0]),
    ('projectiles', 'FreeArcProjectileSlot([0, 0])', 0),
    ('projectiles', 'NumberOfActiveProjectiles(NewProjectilePool(4))', 0),
    ('projectiles', 'FreeProjectileSlot([[1], 0])', 1),
    ('projectiles', 'CountOf(NewProjectilePool(100))', 64),
    ('projectiles', 'CountOf(NewArcProjectilePool(100))', 64),

    ('maps', 'IsCurrentMap(Map.Workshop_Expanse) || IsCurrentMap(Map.Workshop_Expanse_Night)', True),
    ('maps', 'MapNameOf(2)', 'Black Forest'),
    ('maps', 'MapRadiusOf(2)', 43.6),
]

# methods: (group, statements on the scratch variables T0..T2, expression, expected)
METHOD_CASES = [
    ('arrays', 'SumArray(T0, T1, [1, 2, 3, 4]);', 'T0', 10),
    ('arrays', 'AverageArray(T0, T1, [2, 4, 9]);', 'T0', 5),
    ('inventory', 'T0 = [1]; T1 = [5]; AddToStack(T0, T1, 1, 2);', 'T1', [7]),
    ('inventory', 'T0 = [1]; T1 = [5]; AddToStack(T0, T1, 4, 1);', 'T0', [1, 4]),
    ('inventory', 'T0 = [1, 4]; T1 = [2, 3]; TakeFromStack(T0, T1, 1, 5);', 'T0', [4]),
    ('inventory', 'T0 = [1, 4]; T1 = [2, 3]; TakeFromStack(T0, T1, 1, 5);', 'T1', [3]),
    ('inventory', 'T0 = [1, 4]; T1 = [2, 3]; TakeFromStack(T0, T1, 4, 1);', 'T1', [2, 2]),
    # a full pool: the free slot is -1, so a check before firing knows the shot won't fire
    ('projectiles', 'T0 = NewProjectilePool(2); FireStraightProjectile(T0, HostPlayer()); FireStraightProjectile(T0, HostPlayer());',
     'FreeProjectileSlot(T0)', -1),
    ('projectiles', 'T0 = NewArcProjectilePool(1); FireArcProjectile(T0, HostPlayer());', 'FreeArcProjectileSlot(T0)', -1),
    ('inventory', 'T0 = [3, 1, 3]; RemoveOneFromInventory(T0, 3);', 'CountOf(T0)', 2),
    # rotations are stored first, the way a mode would use them (pasting them into each other makes huge expressions)
    ('quaternions', 'T0 = RotationFromAxisAngle(Up(), 90);', 'AbsoluteValue(XOf(VectorRotatedBy(T0, Forward())))', 1),
    # the library promises its rotations match the workshop's own angles
    ('quaternions', 'T0 = RotationFromYawPitchRoll(30, 0, 0);', 'DistanceBetween(VectorRotatedBy(T0, Forward()), DirectionFromAngles(30, 0))', 0),
    ('quaternions', 'T0 = RotationFromYawPitchRoll(30, 20, 0);', 'DistanceBetween(VectorRotatedBy(T0, Forward()), DirectionFromAngles(30, 20))', 0),
    ('quaternions', 'T0 = RotationFromAxisAngle(Up(), 90);', 'RotationAngle(T0)', 90),
    ('quaternions', 'T0 = RotationFromAxisAngle(Left(), 60);', 'RotationAxis(T0)', V(1, 0, 0)),
    ('quaternions', 'T0 = RotationFromAxisAngle(Up(), 45); T1 = CombinedRotation(T0, T0);', 'RotationAngle(T1)', 90),
    ('quaternions', 'T0 = RotationFromAxisAngle(Up(), 70); T1 = VectorRotatedBy(T0, Vector(1, 2, 3)); T2 = InverseRotation(T0);',
     'VectorRotatedBy(T2, T1)', V(1, 2, 3)),
    ('quaternions', 'T0 = RotationFromAxisAngle(Left(), 30); T1 = LocalToWorldSpot(Vector(5, 0, 0), T0, Vector(1, 2, 3));',
     'WorldToLocalSpot(Vector(5, 0, 0), T0, T1)', V(1, 2, 3)),
    ('quaternions', 'T1 = Forward(); T2 = Left(); T0 = RotationFromTo(T1, T2);', 'VectorRotatedBy(T0, Forward())', V(1, 0, 0)),
    ('quaternions', 'T0 = RotationFromAxisAngle(Up(), 0); T1 = RotationFromAxisAngle(Up(), 90); T2 = SlerpedRotation(T0, T1, 0.5);',
     'RotationAngle(T2)', 45),
    ('quaternions', 'T0 = RotationFromAxisAngle(Up(), 0);', 'RotationForward(T0)', V(0, 0, 1)),
    ('quaternions', 'T1 = Left(); T0 = LookAtRotation(T1);', 'RotationForward(T0)', V(1, 0, 0)),
    ('quaternions', 'T1 = Left(); T0 = LookAtRotation(T1);', 'RotationUp(T0)', V(0, 1, 0)),
]


# ---------- checks in the game ----------
# Real projectiles, stepped by their own rules (sharing one loop and one work variable), against a dummy bot on the other
# team, on the open floor of Workshop Expanse (y = 0). Each is (what, statements, Result, the condition Result must meet):
# the expected outcomes come from where things are, not from the library's code.
GAME_SETUP = """    ArcPool = NewArcProjectilePool(4);
    CustomPool = NewProjectilePool(4);
    ShowArcProjectilePoolAsEffect(DrawLoop, ArcPool, Effect.Sphere, Color.Red, 0.3);
    ShowProjectilePoolAsOrbs(DrawLoop, CustomPool, 0.3);
    CreateDummyBot(Hero.Ana, OppositeTeamOf(TeamOf(HostPlayer())), -1, Vector(0, 0, 20), Vector(0, 0, -1));
    Bot = LastCreatedEntity();
    Wait(2, WaitBehavior.IgnoreCondition);"""

GAME_CHECKS = [
    ('an arc projectile dropped from 6 m lands on the floor under it',
     'T1 = FreeArcProjectileSlot(ArcPool); T2 = TotalTimeElapsed(); '
     'LaunchArcProjectile(ArcPool, Vector(0, 6, 10), Vector(0, -10, 0), [Bot], null, 0, Vector(0, 0, 0), 0, 3); '
     'WaitUntil(HasArcProjectileEnded(ArcPool, T1), 3)',
     'ArcProjectileHitPosition(ArcPool, T1)', 'DistanceBetween(Result, Vector(0, 0, 10)) <= 0.2'),
    ('...0.6 seconds after it was dropped', '', '(<ArcProjectile>ArcPool[T1]).EndTime - T2', 'AbsoluteValue(Result - 0.6) <= 0.1'),
    ('an arc projectile fired at the bot hits it',
     'RemoveArcProjectile(ArcPool, T1); T1 = FreeArcProjectileSlot(ArcPool); '
     'LaunchArcProjectile(ArcPool, Vector(0, 1.2, 0), Vector(0, 0, 30), [Bot], null, 0, Vector(0, 0, 0), 0.3, 3); '
     'WaitUntil(HasArcProjectileEnded(ArcPool, T1), 3)',
     'PlayerHitByArcProjectile(ArcPool, T1)', 'Result == Bot'),
    ('...and ends at its body', '', 'ZOf(ArcProjectileHitPosition(ArcPool, T1))', 'IsBetween(Result, 18.5, 20)'),
    ('with nothing in the way, an arc projectile ends where its life runs out',
     'RemoveArcProjectile(ArcPool, T1); T1 = FreeArcProjectileSlot(ArcPool); '
     'LaunchArcProjectile(ArcPool, Vector(0, 6, -10), Vector(0, 0, -10), [Bot], null, 0, Vector(0, 0, 0), 0, 0.5); '
     'WaitUntil(HasArcProjectileEnded(ArcPool, T1), 3)',
     'ArcProjectileHitPosition(ArcPool, T1)', 'DistanceBetween(Result, Vector(0, 6, -15)) <= 0.2'),
    ('...with no player hit', '', 'PlayerHitByArcProjectile(ArcPool, T1)', 'Result == null'),
    ('EndArcProjectile ends one where it is',
     'RemoveArcProjectile(ArcPool, T1); T1 = FreeArcProjectileSlot(ArcPool); '
     'LaunchArcProjectile(ArcPool, Vector(0, 6, -20), Vector(0, 0, -2), [Bot], null, 0, Vector(0, 0, 0), 0, 5); '
     'Wait(0.5, WaitBehavior.IgnoreCondition); EndArcProjectile(ArcPool, T1)',
     'ArcProjectileHitPosition(ArcPool, T1)', 'HasArcProjectileEnded(ArcPool, T1) && DistanceBetween(Result, Vector(0, 6, -21)) <= 0.15'),
    ('a custom shot at the bot hurts it by its damage, once',
     'RemoveArcProjectile(ArcPool, T1); T0 = Health(Bot); '
     'FireCustomProjectile(CustomPool, ProjectileKindStraight, HostPlayer(), Vector(0, 1.2, 0), Vector(0, 0, 30), 40, 2, 3); '
     'WaitUntil(NumberOfActiveProjectiles(CustomPool) == 0, 4)',
     'T0 - Health(Bot)', 'AbsoluteValue(Result - 40) <= 0.5'),
    ('a custom shot into the floor goes off at once',
     'T2 = TotalTimeElapsed(); '
     'FireCustomProjectile(CustomPool, ProjectileKindStraight, HostPlayer(), Vector(10, 4, 10), Vector(0, -20, 0), 40, 2, 3); '
     'WaitUntil(NumberOfActiveProjectiles(CustomPool) == 0, 3)',
     'TotalTimeElapsed() - T2', 'Result <= 0.6'),
    ('with nothing in the way, a custom shot fades when its life runs out',
     'T2 = TotalTimeElapsed(); '
     'FireCustomProjectile(CustomPool, ProjectileKindStraight, HostPlayer(), Vector(0, 6, -10), Vector(0, 0, -10), 40, 2, 0.5); '
     'WaitUntil(NumberOfActiveProjectiles(CustomPool) == 0, 3)',
     'TotalTimeElapsed() - T2', 'IsBetween(Result, 0.4, 0.8)'),
]

GAME_RULES = """rule: "Step the arc projectiles of the checks in the game"
if (NumberOfFlyingArcProjectiles(ArcPool) > 0)
{
    StepArcProjectiles(ArcPool, PoolLoop, PoolWork);
    Wait(0.08, WaitBehavior.IgnoreCondition);
    LoopIfConditionIsTrue();
}

rule: "Step the flying custom projectiles of the checks in the game"
if (NumberOfActiveProjectiles(CustomPool) > 0)
{
    StepFlyingProjectiles(CustomPool, PoolLoop, PoolWork);
    Wait(0.05, WaitBehavior.IgnoreCondition);
    LoopIfConditionIsTrue();
}

rule: "Step the landed custom projectiles of the checks in the game"
if (NumberOfActiveProjectiles(CustomPool) > 0)
{
    StepLandedProjectiles(CustomPool, PoolLoop, PoolWork);
    Wait(0.05, WaitBehavior.IgnoreCondition);
    LoopIfConditionIsTrue();
}
"""


# compressed data: encode with the repository's encoder, expect what its Python copy of the decoder gives back
def compression_cases():
    table = B.load_table()
    out = []
    names = {'0.25': 'Quarter', '0.1': 'Tenth', '0.01': 'Hundredth', '0.001': 'Thousandth'}
    numbers = [1.5, -2.25, 100]
    vectors = [[1, 2, 3], [-4.5, 6, -7.25]]
    for accuracy, name in names.items():
        _, strings = B.encode(accuracy, 'numbers', numbers, table)
        data = '[' + ', '.join('"' + s + '"' for s in strings) + ']'
        out.append(('compression', f'NumberOf{name}Numbers({data})', len(numbers)))
        for i in range(len(numbers)):
            out.append(('compression', f'{name}NumberAt(Table, {data}, {i})', B.decode_number(accuracy, table, strings, i)))
        _, strings = B.encode(accuracy, 'vectors', [axis for vector in vectors for axis in vector], table)
        data = '[' + ', '.join('"' + s + '"' for s in strings) + ']'
        out.append(('compression', f'NumberOf{name}Vectors({data})', len(vectors)))
        for i in range(len(vectors)):
            out.append(('compression', f'{name}VectorAt(Table, {data}, {i})', V(*B.decode_vector(accuracy, table, strings, i))))
    return out


# ---------- writing the mode ----------

def runtime(expression):
    """Every number and built-in direction written in the expression (outside string literals) gets a runtime zero added."""
    parts = re.split(r'("(?:[^"\\]|\\.)*")', expression)
    for k in range(0, len(parts), 2):
        parts[k] = re.sub(r'(?<![\w.])(\d+(?:\.\d+)?)(?![\w.])', r'(\1 + Zero)', parts[k])
        parts[k] = re.sub(r'(?<![\w.])(Forward|Backward|Left|Right|Up|Down)\(\)', r'(\1() + ZeroVector)', parts[k])
    return ''.join(parts)


def number(value):
    text = f'{value:.6f}'.rstrip('0').rstrip('.')
    return '0' if text in ('', '-0') else text


def ostw_value(value):
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, (int, float)):
        return number(value)
    if isinstance(value, str):
        return '"' + value.replace('\\', '\\\\').replace('"', '\\"').replace('\n', '\\n') + '"'
    if isinstance(value, V):
        return f'Vector({number(value.x)}, {number(value.y)}, {number(value.z)})'
    if isinstance(value, list):
        return '[' + ', '.join(ostw_value(v) for v in value) + ']'
    raise TypeError(value)


def check(expected, tolerance=None):
    """The condition that Result has the expected value."""
    if isinstance(expected, bool):
        return f'Result == {ostw_value(expected)}'
    if isinstance(expected, (int, float)):
        tol = tolerance if tolerance is not None else 0.001 * max(1, abs(expected))
        return f'AbsoluteValue(Result - {number(expected)}) <= {number(tol)}'
    if isinstance(expected, str):
        return f'Result == {ostw_value(expected)}'
    if isinstance(expected, V):
        tol = tolerance if tolerance is not None else 0.001 * max(1, length(expected.x, expected.y, expected.z))
        return f'DistanceBetween(Result, {ostw_value(expected)}) <= {number(tol)}'
    if isinstance(expected, list):
        each = (f'AbsoluteValue(ArrayElement() - {ostw_value(expected)}[CurrentArrayIndex()]) <= 0.001'
                if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in expected)
                else f'ArrayElement() == {ostw_value(expected)}[CurrentArrayIndex()]')
        return f'CountOf(Result) == {len(expected)} && IsTrueForAll(Result, {each})' if expected else 'CountOf(Result) == 0'
    raise TypeError(expected)


def label(group, expression):
    text = f'{group}: {expression}'.replace('"', "'")
    return text if len(text) <= 70 else text[:67] + '...'


CHECK = ['// Counts a check, and records it when it failed (a subroutine, so its actions are in the mode once).',
         'void Check(Boolean passed, Number id, String what) "Check"', '{', '    ChecksRun += 1;', '    if (!passed)', '    {',
         '        Failures = Append(Failures, <"#<0> <1>: got <2>", id, what, Result>);',
         '        LogToInspector(<"FAIL #<0> <1>: got <2>", id, what, Result>);', '    }', '}', '']


def write_mode(path, title, about, variables, subroutines, start, calls, rules=''):
    """One test mode: its variables, the Check subroutine, its checks, then a rule that runs them and shows the results."""
    lines = [f'// Written by tests/selftest.py: {about}. Don\'t edit it by hand;', '// change the checks in tests/selftest.py and run it again.',
             'import "../library.ostw";', 'import "self-test.lobby";', ''] + variables + [
             'globalvar define Result;', 'globalvar define ChecksRun;', 'globalvar define Failures;', 'globalvar define Finished;', ''] + CHECK
    lines += subroutines + ([rules] if rules else [])
    lines += ['rule: "Run every check, then show the results"', '{', '    Failures = [];'] + start + [
        f'    CreateHudText(AllPlayers(Team.All), Finished ? <"{title}: <0> of <1> checks passed", ChecksRun - CountOf(Failures), ChecksRun> :',
        f'        <"{title}: <0> checks run...", ChecksRun>, null, null, Location.Top, 0, Finished && CountOf(Failures) == 0 ? Color.Green :',
        '        (Finished ? Color.Red : Color.White), Color.White, Color.White, HudTextRev.VisibleToSortOrderStringAndColor, Spectators.DefaultVisibility);',
        '    CreateHudText(AllPlayers(Team.All), null, "Every failure is in the Workshop Inspector too", null, Location.Top, 1, Color.White, Color.White,',
        '        Color.White, HudTextRev.VisibleToSortOrderStringAndColor, Spectators.DefaultVisibility);']
    for k in range(8):
        lines.append(f'    CreateHudText(CountOf(Failures) > {k} ? AllPlayers(Team.All) : null, null, null, Failures[{k}], Location.Left, {k}, Color.White,'
                     ' Color.White, Color.Red, HudTextRev.VisibleToSortOrderStringAndColor, Spectators.DefaultVisibility);')
    lines += calls + ['    Finished = true;', '}', '']
    open(path, 'w', encoding='utf-8').write('\n'.join(lines))


def write_self_test(path, per_group=10):
    cases = [(g, None, e, x, t[0] if t else None) for g, e, x, *t in CASES] + [(g, s, e, x, None) for g, s, e, x in METHOD_CASES]
    cases += [(g, None, e, x, None) for g, e, x in compression_cases()]
    groups = [cases[k:k + per_group] for k in range(0, len(cases), per_group)]
    subroutines = []
    for n, group in enumerate(groups):
        subroutines += [f'void Checks{n}() "Checks {n + 1}"', '{']
        for k, (g, setup, expression, expected, tolerance) in enumerate(group):
            idx = n * per_group + k + 1
            subroutines.append(f'    // #{idx}  {g}: {expression[:110]}')
            if setup:
                subroutines += ['    ' + st.strip() + ';' for st in runtime(setup).split(';') if st.strip()]
            subroutines.append(f'    Result = {runtime(expression)};')
            subroutines.append(f'    Check({check(expected, tolerance)}, {idx}, "{label(g, expression)}");')
        subroutines += ['}', '']
    variables = ['globalvar define Zero;                    // 0, set while the game runs, so OSTW can\'t work the checks out itself',
                 'globalvar define ZeroVector;              // Vector(Zero, Zero, Zero), for the same reason',
                 'globalvar define Table;                   // Base1024Table() for the compression checks',
                 'globalvar define T0;', 'globalvar define T1;', 'globalvar define T2;']
    start = ['    Zero = 0;', '    ZeroVector = Vector(Zero, Zero, Zero);', '    Table = Base1024Table();',
             '    // Overwatch\'s own conventions, to read failures by. The library\'s math assumes the usual cross product (Left cross Forward',
             '    // is Down, which is also what OSTW computes) and a yaw of 0 for Forward.',
             '    CreateHudText(AllPlayers(Team.All), null, null, <"Overwatch: Left cross Forward = <0>, yaw of Forward = <1>", CrossProduct(Left() + ZeroVector,',
             '        Forward()), HorizontalAngleFromDirection(Forward() + ZeroVector)>, Location.Right, 0, Color.White, Color.White, Color.White,',
             '        HudTextRev.VisibleToSortOrderStringAndColor, Spectators.DefaultVisibility);']
    calls = [line for n in range(len(groups)) for line in (f'    Checks{n}();', '    MinWait();')]
    write_mode(path, 'Library self-test', "checks the library's deterministic macros in Overwatch itself", variables, subroutines, start, calls)
    print(f'{len(cases)} checks in {len(groups)} groups -> {path}')


def write_game_test(path):
    subroutines = ['// Real projectiles against a dummy bot: they take a few seconds.', 'void GameChecks() "Checks in the game"', '{', GAME_SETUP]
    for k, (what, statements, result, condition) in enumerate(GAME_CHECKS):
        subroutines.append(f'    // #{k + 1}  game: {what}')
        subroutines += ['    ' + st.strip() + ';' for st in statements.split(';') if st.strip()]
        subroutines.append(f'    Result = {result};')
        subroutines.append(f'    Check({condition}, {k + 1}, "{label("game", what)}");')
    subroutines += ['    DestroyAllDummyBots();', '}', '']
    variables = ['globalvar define ArcPool;                 // two projectile pools, their loop and work variables (shared: no',
                 'globalvar define CustomPool;              // step method waits), and a dummy bot to shoot at',
                 'globalvar define PoolLoop;', 'globalvar define PoolWork;', 'globalvar define DrawLoop;', 'globalvar define Bot;',
                 'globalvar define T0;', 'globalvar define T1;', 'globalvar define T2;']
    write_mode(path, 'Library game test', 'fires the projectile pools at a dummy bot in Overwatch and checks what they hit', variables,
               subroutines, [], ['    GameChecks();'], GAME_RULES)
    print(f'{len(GAME_CHECKS)} checks in the game -> {path}')


if __name__ == '__main__':
    write_self_test(os.path.join(HERE, 'self-test.ostw'))
    write_game_test(os.path.join(HERE, 'game-test.ostw'))
