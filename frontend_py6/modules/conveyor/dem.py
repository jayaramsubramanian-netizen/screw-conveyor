"""
modules/conveyor/dem.py — 2D granular sim for the screw-conveyor viewer
═══════════════════════════════════════════════════════════════════════════
A lightweight, numpy-only granular simulation used to animate material flow in
the 2D views. It is tuned for believable, real-time animation inside the PySide
viewport — not research-grade accuracy — but the geometry and drive are taken
from the engine's own outputs (diameter, shaft size, speed, pitch, fill level,
conveying velocity, repose/abrasion class).

Method: Position-Based Dynamics (PBD). Each frame applies gravity, predicts
positions, then relaxes non-penetration constraints (particle–particle and
particle–wall) over a few iterations and recovers velocity from the net motion.
PBD is unconditionally stable at a 1/60 s frame step, so it animates smoothly
where a stiff force-based DEM would explode. Particle–particle overlap is
resolved vectorised in numpy (O(N²)); counts are kept modest (≈150–240).

Two geometries:
  RadialDEM — a true cross-section: circular bore, centre shaft, and a rotating
              flight paddle that lifts and tumbles the bed.
  AxialDEM  — a longitudinal slice: flight faces advance at the conveying
              velocity and push the bed forward through the trough.

Units are SI (metres, seconds); the renderer scales physical coordinates.
"""

from __future__ import annotations

import math

import numpy as np


class _PBD:
    """Shared Position-Based Dynamics state and integrator."""

    def __init__(self, pos: np.ndarray, rad: np.ndarray, *, g: float = 9.81,
                 iters: int = 7, damp: float = 0.985, mu: float = 0.5):
        self.pos = pos.astype(float)
        self.vel = np.zeros_like(self.pos)
        self.rad = rad.astype(float)
        self.g = g
        self.iters = iters
        self.damp = damp                 # linear velocity damping (settling)
        self.mu = mu                     # tangential velocity retention 0..1
        # Constraint weight ∝ 1/area so big grains shove small ones.
        self._w = 1.0 / np.maximum(math.pi * self.rad ** 2, 1e-9)

    # ── particle–particle non-penetration (vectorised push-apart) ────────────
    def _solve_contacts(self) -> None:
        p, r, w = self.pos, self.rad, self._w
        dx = p[:, None, :] - p[None, :, :]
        dist2 = np.einsum("ijk,ijk->ij", dx, dx)
        np.fill_diagonal(dist2, np.inf)
        dist = np.sqrt(dist2)
        rsum = r[:, None] + r[None, :]
        overlap = rsum - dist
        mask = overlap > 0.0
        if not mask.any():
            return
        inv_dist = np.where(dist > 1e-12, 1.0 / dist, 0.0)
        nrm = dx * inv_dist[..., None]                 # unit i←j
        wsum = w[:, None] + w[None, :]
        share = np.where(mask, overlap * (w[:, None] / np.maximum(wsum, 1e-12)),
                         0.0)
        corr = (0.8 * share)[..., None] * nrm          # 0.8 = relaxation
        self.pos += corr.sum(axis=1)

    def _apply_walls(self) -> None:                     # overridden
        pass

    def step(self, dt: float) -> None:
        self.vel[:, 1] -= self.g * dt
        self.vel *= self.damp
        prev = self.pos.copy()
        self.pos += self.vel * dt
        self._external(dt)
        for _ in range(self.iters):
            self._solve_contacts()
            self._apply_walls()
        # Recover velocity from the net corrected motion.
        self.vel = (self.pos - prev) / max(dt, 1e-6)

    def _external(self, dt: float) -> None:             # overridden (drive)
        pass

    @property
    def xy(self) -> np.ndarray:
        return self.pos


def _seed_grid(n: int, x0: float, x1: float, y0: float, y1: float,
               r: float, jitter: float = 0.3) -> np.ndarray:
    w, h = x1 - x0, y1 - y0
    cols = max(1, int(w / (2.1 * r)))
    rows = max(1, int(math.ceil(n / cols)))
    xs = x0 + r + (np.arange(cols) + 0.5) * (w - 2 * r) / max(cols, 1)
    ys = y0 + r + (np.arange(rows) + 0.5) * (h - 2 * r) / max(rows, 1)
    gx, gy = np.meshgrid(xs, ys)
    pts = np.column_stack([gx.ravel(), gy.ravel()])[:n]
    pts = pts + (np.random.rand(*pts.shape) - 0.5) * (2 * r * jitter)
    return pts


class RadialDEM(_PBD):
    """Cross-section: circular bore (radius R), centre shaft (r_shaft) and a
    rotating flight paddle at angular speed ω. The bed settles at the base and
    is lifted/tumbled where the paddle passes."""

    def __init__(self, R: float, r_shaft: float, fill: float, omega: float,
                 abr: str = "Medium", n: int = 200):
        self.R = float(R)
        self.r_shaft = max(float(r_shaft), 0.05 * R)
        self.omega = float(omega)
        self.theta = 0.0
        bore_area = math.pi * (self.R ** 2 - self.r_shaft ** 2)
        bed_area = min(0.85, max(0.05, fill)) * bore_area
        rad = math.sqrt(bed_area / (max(n, 1) * math.pi)) * 0.95
        rad = float(np.clip(rad, 0.012 * R, 0.09 * R))
        pts = _seed_grid(n, -0.75 * R, 0.75 * R, -0.95 * R, 0.0, rad)
        rho = np.hypot(pts[:, 0], pts[:, 1])
        pts = pts[(rho < self.R - rad) & (rho > self.r_shaft + rad)]
        radii = rad * (1.0 + (np.random.rand(len(pts)) - 0.5) * 0.35)
        super().__init__(pts, radii, mu=0.5, damp=0.98)

    def _apply_walls(self) -> None:
        p, r = self.pos, self.rad
        rho = np.hypot(p[:, 0], p[:, 1])
        out = rho > (self.R - r)
        if out.any():
            p[out] = (p[out] / rho[out][:, None]) * (self.R - r[out])[:, None]
        rho = np.hypot(p[:, 0], p[:, 1])
        inn = rho < (self.r_shaft + r)
        if inn.any():
            safe = np.maximum(rho[inn], 1e-9)[:, None]
            p[inn] = (p[inn] / safe) * (self.r_shaft + r[inn])[:, None]

    def _external(self, dt: float) -> None:
        self.theta = (self.theta + self.omega * dt) % (2 * math.pi)
        # Paddle drag: particles in a wedge around the flight get carried
        # tangentially (then gravity makes them cascade down the free surface).
        p = self.pos
        ang = np.arctan2(p[:, 1], p[:, 0])
        d = (ang - self.theta + math.pi) % (2 * math.pi) - math.pi
        near = np.abs(d) < 0.45
        if near.any():
            rho = np.hypot(p[near, 0], p[near, 1])
            tang = np.column_stack([-p[near, 1], p[near, 0]]) / \
                np.maximum(rho, 1e-9)[:, None]
            self.pos[near] += tang * (self.omega * rho)[:, None] * dt * 0.8


class AxialDEM(_PBD):
    """Longitudinal slice: trough of length Lx, depth Dy. Flight faces spaced
    one pitch apart advance along +x at the conveying velocity, pushing the bed
    forward; particles leaving the right wall re-enter at the left."""

    def __init__(self, Lx: float, Dy: float, fill: float, pitch: float,
                 v_ax: float, abr: str = "Medium", n: int = 160):
        self.Lx = float(Lx)
        self.Dy = float(Dy)
        self.pitch = float(np.clip(pitch, 0.08 * Lx, 0.5 * Lx))
        self.v_ax = max(float(v_ax), 0.02)
        self.flight_x = 0.0
        bed_area = min(0.9, max(0.08, fill)) * (Lx * Dy)
        rad = math.sqrt(bed_area / (max(n, 1) * math.pi)) * 0.98
        rad = float(np.clip(rad, 0.02 * Dy, 0.08 * Dy))
        pts = _seed_grid(n, 0, Lx, 0, min(Dy, fill * Dy * 1.8), rad)
        radii = rad * (1.0 + (np.random.rand(len(pts)) - 0.5) * 0.22)
        super().__init__(pts, radii, mu=0.5, damp=0.99)
        # Per-grain advection factor: the seed grid exits in aligned columns, so
        # a rigid v_ax recycles feed in bursts (a clump at the inlet). A small
        # speed spread smears the columns into a continuous conveyed stream.
        self.vfac = 1.0 + (np.random.rand(len(self.pos)) - 0.5) * 0.16

    def _apply_walls(self) -> None:
        # Closed box during the PBD solve — the trough floor/ceiling and both
        # ends. Conveying and wrap-around are handled in step() AFTER velocity
        # recovery (see below), so they never inject spurious velocity.
        p, r = self.pos, self.rad
        p[:, 1] = np.clip(p[:, 1], r, self.Dy - r)
        p[:, 0] = np.clip(p[:, 0], r, self.Lx - r)

    def step(self, dt: float) -> None:
        # Standard PBD step inside a closed box, then advect + wrap as a pure
        # position shift. Doing the wrap here — not inside the solve — matters:
        # the base class recovers velocity as (pos - prev)/dt, so teleporting a
        # grain from the right edge back to the left during the solve would be
        # read as a huge leftward velocity and would drag the whole bed upstream
        # (the old recycle did exactly that). Shifting after velocity recovery
        # keeps each grain's real velocity and gives uniform conveying.
        self.vel[:, 1] -= self.g * dt
        self.vel *= self.damp
        prev = self.pos.copy()
        self.pos += self.vel * dt
        for _ in range(self.iters):
            self._solve_contacts()
            self._apply_walls()
        self.vel = (self.pos - prev) / max(dt, 1e-6)

        # Conveying: advance the bed downstream, flights in step with it.
        self.flight_x = (self.flight_x + self.v_ax * dt) % self.pitch
        self.pos[:, 0] += self.v_ax * self.vfac * dt
        # Periodic wrap: a grain past the outlet re-enters at the inlet keeping
        # its height and velocity, so density stays uniform — no feed tower, no
        # upstream drift.
        span = self.Lx - 2.0 * self.rad
        over = self.pos[:, 0] > self.Lx - self.rad
        if over.any():
            self.pos[over, 0] -= span[over]
