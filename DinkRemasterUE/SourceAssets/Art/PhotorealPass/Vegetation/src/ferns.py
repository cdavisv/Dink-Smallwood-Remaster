"""Two fern crowns, with the same roots, tips and wind phases at every distance."""
import math
import random

import numpy as np

from bl_tree import MeshB, nrm
from veg_broadleaf import FERN_T

# Preserve the original close mesh envelopes in metres. Placed crowns,
# environment scatter and the pine glade all use the same base-centre pivot.
SIZE = {'SM_Veg_Fern_01': (1.47265888,1.36127174,.57835996),
        'SM_Veg_Fern_02': (.99118156,1.18444848,.35392332)}
GRIDS = ((12,4),(8,2),(4,2))
UP = np.array([0.,0.,1.])


def frond(mesh, rng, age, yaw, level):
    """A rising stem curves outwards and nods under the weight of the leaflets."""
    radial = np.array([math.cos(yaw),math.sin(yaw),0.])
    side = np.cross(UP,radial)
    reach = (.26+.51*age**.79)*rng.uniform(.92,1.08)
    rise = (.65-.22*age)*rng.uniform(.9,1.04)
    fall = rise*(.33333333+.41*age)
    width = rng.uniform(.29,.39)*(.76+.24*age)
    lean = rng.uniform(-.09,.09)
    twist = rng.uniform(-.48,.48)
    phase = rng.random()
    u0,v0,u1,v1 = rng.choice(FERN_T)
    if rng.random()<.5:
        v0,v1 = v1,v0
    verts, normals, uv, wind, faces = [],[],[],[],[]
    rows,cols = GRIDS[level]
    for i in range(rows+1):
        t = i/rows
        # The central rib runs along U. A shallow fold opens out from
        # the crown, flattening as it twists towards the fine tip.
        center = (radial*(.022+reach*t*(.43+.57*t)) + side*lean*t*t
                  + UP*(rise*t*(2.-t)-fall*t*t))
        tangent = nrm(radial*reach*(.43+1.14*t)+side*2*lean*t
                      + UP*2*(rise-(rise+fall)*t))
        across = nrm(np.cross(UP,tangent))
        across = across*math.cos(twist*t)+np.cross(tangent,across)*math.sin(twist*t)
        normal = np.cross(tangent,across)
        for j in range(cols+1):
            s = 2*j/cols-1
            # Narrow the transparent margins near the anchor and keep the
            # leaflets at full width across the broad part of the frond.
            span = width*.5*(.36+.64*min(1.,t*4))
            fold = min(1.,4*t)*(.20-.14*t)
            p = center+span*(s*across-normal*fold*s*s)
            verts.append(p)
            normals.append(nrm(normal+across*(2*fold*s)))
            uv.append((u0+(u1-u0)*t, v0+(v1-v0)*j/cols))
            wind.append((0.,phase,t*t*(3-2*t),0.))
            if i and j:
                k = i*(cols+1)+j
                faces.append((k-cols-2,k-cols-1,k,k-1))
    mesh.poly(verts,normals,uv,0,wind,faces)


def build(name,level,material):
    large = name.endswith('01')
    rng = random.Random(2107 if large else 2213)
    count = 13 if large else 9
    mesh = MeshB()
    for k in range(count):
        # Inner, younger fronds stand upright between the splayed older ones.
        frond(mesh,rng,k/(count-1),k*2.39996+rng.uniform(-.14,.14),level)
    xyz = np.array(mesh.v)
    scale = np.array(SIZE[name])/np.ptp(xyz,0)
    mesh.v = list((xyz-xyz.min(0))*scale-np.array(SIZE[name])*[.5,.5,0])
    mesh.n = [nrm(n/scale) for n in mesh.n]
    return mesh.build(f'{name}_LOD{level}',[material])
