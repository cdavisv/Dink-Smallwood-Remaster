# /// script
# requires-python = ">=3.10"
# dependencies = ["pymunk==7.4.0", "shapely==2.2.0"]
# ///
"""Settle parallel billets in cross-section. Read metre coordinates and return centimetre poses."""
import json
import sys

import pymunk as pm
from shapely import MultiPoint, Polygon
from shapely.ops import unary_union


def settle(profiles):
    # The rack is 220 cm wide. End posts are 4.2 cm in radius, centred at
    # +/-106 cm. The twin bearer poles reach 9 cm at their crowns.
    half, floor = 101.8, 9.
    scale = 1.05
    space = pm.Space()
    space.gravity = (0, -981)
    space.iterations = 75
    space.collision_slop = .001
    space.damping = .57
    for a, b in [((-half, floor), (half, floor)), ((-half, floor), (-half, 300)),
                 ((half, floor), (half, 300))]:
        rail = pm.Segment(space.static_body, a, b, 0)
        rail.friction = .91
        space.add(rail)
    bodies = []
    for profile in profiles:
        sections = [pm.Vec2d(x * 100, z * 100) for x, z in profile]
        hull = MultiPoint(sections).convex_hull
        centre = pm.Vec2d(*hull.centroid.coords[0])
        ring = [(pm.Vec2d(x, z) - centre) * scale for x, z in list(hull.exterior.coords)[:-1]]
        mass = hull.area / 100
        body = pm.Body(mass, pm.moment_for_poly(mass, ring))
        shape = pm.Poly(body, ring)
        shape.friction = .29
        shape.elasticity = .025
        body.position = (centre.x, 25 + (centre.y - floor) * 1.85)
        space.add(body, shape)
        bodies.append((body, shape, centre, sections))

    # Let the wood roll into gaps before friction locks the stack.
    for tick in range(1400):
        if tick == 480:
            for _, shape, _, _ in bodies:
                shape.friction = .76
        space.step(1 / 240)

    poses, ends = [], []
    for body, _, centre, section in bodies:
        if body.velocity.length > .01 or abs(body.angular_velocity) > .001:
            raise ValueError('Unsettled firewood')
        ends.append(Polygon([body.local_to_world((point - centre) * scale) for point in section]))
        poses.append([*centre, *body.position, body.angle])
    for i, end in enumerate(ends):
        if not end.is_valid or end.bounds[0] < -half - .01 or end.bounds[2] > half + .01:
            raise ValueError(f'Invalid billet {i}')
        if end.bounds[1] < floor - .01 or end.bounds[3] > 112:
            raise ValueError(f'Outside rack at billet {i}')
        if end.bounds[1] > floor + .01 and not any(
            s.centroid.y < end.centroid.y and end.distance(s) <= .01 for s in ends
        ):
            raise ValueError(f'No lower support for billet {i}')
        if any(end.intersection(other).area > .05 for other in ends[:i]):
            raise ValueError(f'Intersecting billet {i}')
    face = unary_union(ends)
    fill = face.area / (2 * half * (face.bounds[3] - floor))
    if fill < .73:
        raise ValueError('Check large gaps in the rack')
    return dict(poses=poses, scale=scale, coverage=round(fill, 4))


if __name__ == '__main__':
    print(json.dumps(settle(json.load(sys.stdin))))
