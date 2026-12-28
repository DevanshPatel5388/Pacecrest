"""Motion for every element: damped springs, friction and rubber bands on one shared clock.

The spring solves m*x'' = -k*(x - target) - c*x' exactly for each frame, so motion looks
the same at 60 Hz and 144 Hz. Changing a target keeps the current speed, which gives
elements inertia when they are interrupted.
"""
import math
import time
from dataclasses import dataclass

from PySide6.QtCore import QTimer, Qt
from shiboken6 import isValid


@dataclass(frozen=True)
class Spring:
    """A damped spring. stiffness is N/m, damping is N*s/m, for a mass in kg."""
    stiffness: float
    damping: float

    @classmethod
    def of(cls, duration, bounce=0.0):
        """Build a unit-mass spring from a perceived duration and a bounce of 0 to 1."""
        return cls((2 * math.pi / duration) ** 2, (1 - bounce) * 4 * math.pi / duration)

    def step(self, offset, speed, mass, dt):
        """Advance an offset from the target by dt seconds.

        @return (offset, speed) after dt.
        """
        omega = math.sqrt(self.stiffness / mass)
        decay = self.damping / (2 * mass)
        spread = decay * decay - omega * omega
        fall = math.exp(-decay * dt)
        if abs(spread) < 1e-6:  # critically damped
            slope = speed + decay * offset
            return (offset + slope * dt) * fall, (speed - decay * slope * dt) * fall
        if spread < 0:  # underdamped: passes the target, then settles
            wave = math.sqrt(-spread)
            c, s = math.cos(wave * dt), math.sin(wave * dt)
            slope = (speed + decay * offset) / wave
            return (offset * c + slope * s) * fall, \
                (speed * c - (decay * slope + wave * offset) * s) * fall
        root = math.sqrt(spread)  # overdamped
        fast, slow = -decay - root, -decay + root
        b = (speed - fast * offset) / (slow - fast)
        a = offset - b
        return a * math.exp(fast * dt) + b * math.exp(slow * dt), \
            a * fast * math.exp(fast * dt) + b * slow * math.exp(slow * dt)


SHAPE = Spring.of(0.42, 0.22)   # the notch itself
PRESS = Spring.of(0.22, 0.30)   # buttons and knobs
SLIDE = Spring.of(0.38, 0.12)   # things that travel
FADE = Spring.of(0.30)          # opacity never overshoots


def friction(speed, dt, mu=3.4):
    """Slow a gliding surface.

    @param mu drag per second. Higher stops sooner.
    @return (distance travelled, remaining speed).
    """
    left = speed * math.exp(-mu * dt)
    return (speed - left) / mu, left


def rubber(distance, room, coefficient=0.55):
    """Resist a pull past the end: it follows less and less, and never exceeds room."""
    if not room:
        return 0.0
    pull = abs(distance)
    return math.copysign((1 - 1 / (pull * coefficient / room + 1)) * room, distance)


class Clock:
    """One timer for the whole app. It runs only while something is moving."""

    def __init__(self):
        self.reduced = False
        self.active = {}
        self.timer = None
        self.last = 0.0

    def add(self, body):
        self.active[id(body)] = body
        if self.timer is None:
            self.timer = QTimer()
            self.timer.setTimerType(Qt.PreciseTimer)
            self.timer.timeout.connect(self.tick)
        if not self.timer.isActive():
            self.last = time.perf_counter()
            self.timer.start(8)

    def tick(self):
        now = time.perf_counter()
        dt, self.last = min(now - self.last, 0.05), now  # A stall must not fling things.
        self.advance(dt)

    def advance(self, dt):
        """Move every body by dt, then let each owner redraw once."""
        owners = {}
        for key, body in list(self.active.items()):
            if not isValid(body.owner):
                self.active.pop(key, None)
                continue
            if not body.step(dt):
                self.active.pop(key, None)
            owners[id(body.owner)] = body.owner
        for owner in owners.values():
            if isValid(owner):
                owner.on_frame()
        if not self.active and self.timer:
            self.timer.stop()

    def settle(self, seconds=3.0):
        """Run to rest at once. Used by tests and previews."""
        for _ in range(int(seconds * 120)):
            if not self.active:
                return
            self.advance(1 / 120)


clock = Clock()


class Value:
    """A number with mass, speed and a spring pulling it to its target.

    owner is a widget with on_frame(), called once per frame while anything it owns moves.
    """

    def __init__(self, owner, value=0.0, spring=SLIDE, mass=1.0, rest=0.001):
        self.owner = owner
        self.value = self.target = float(value)
        self.speed = 0.0
        self.spring = spring
        self.mass = mass
        self.rest = rest

    def to(self, target, speed=None):
        """Head for a target, keeping the current speed unless a new one is thrown in."""
        self.target = float(target)
        if speed is not None:
            self.speed = speed
        if clock.reduced:
            self.jump(target)
            self.owner.on_frame()
        elif self.value != self.target or self.speed:
            clock.add(self)

    def jump(self, value):
        """Place the value without motion."""
        self.value = self.target = float(value)
        self.speed = 0.0
        clock.active.pop(id(self), None)

    def step(self, dt):
        """@return False once at rest."""
        offset, self.speed = self.spring.step(self.value - self.target, self.speed, self.mass, dt)
        self.value = self.target + offset
        if abs(offset) < self.rest and abs(self.speed) < self.rest * 20:
            self.value, self.speed = self.target, 0.0
            return False
        return True
