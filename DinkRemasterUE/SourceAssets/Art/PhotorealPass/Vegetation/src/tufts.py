"""Meadow clumps for sequence 65/1 and the less frequent tall grass scatter."""
from math import cos, sin, pi, tau
import random

import numpy as np
from bl_tree import MeshB, nrm

# Keep the bounds of the original high-detail plants, in metres.
SIZE = {'SM_Veg_Grass_Meadow_01':(.63759267,.50596690,.41301775),
        'SM_Veg_Grass_Meadow_02':(.86340356,.99846113,1.01713836),
        'SM_Veg_Grass_Meadow_03':(.56174153,.62397736,.27034113)}
UP = np.array([0.,0.,1.])


def axis(angle):
    return np.array([cos(angle),sin(angle),0.])


def ribbon(mesh, centers, widths, directions, uv, phase, weights, fold=False):
    """Fold live leaves along their midrib. End in one vertex at each fine tip."""
    u0,v0,u1,v1 = uv
    verts,normals,tex,wind,faces = [],[],[],[],[]
    cols = 3 if fold else 2
    last = len(centers)-1
    for i,(center,width,across) in enumerate(zip(centers,widths,directions)):
        tangent = nrm(centers[min(i+1,last)]-centers[max(i-1,0)])
        normal = nrm(np.cross(across,tangent))
        across = nrm(np.cross(tangent,normal))
        v = v0+(v1-v0)*i/last
        tip = width==0
        start = len(verts)
        for x in ((0.,) if tip else (-.5,0.,.5) if fold else (-.5,.5)):
            ridge = .18 if fold and not x and i else 0.
            verts.append(center+width*(across*x-normal*ridge))
            normals.append(nrm(normal*.55+UP*.91+across*x*.73))
            tex.append(((u0+u1)/2+x*(u1-u0),v))
            wind.append((0.,phase,weights[i],0.))
        if i:
            for col in range(cols-1):
                a = start-cols+col
                faces.append((a,a+1,start) if tip else (a,a+1,start+col+1,start+col))
    mesh.poly(verts,normals,tex,0,wind,faces)


def leaf(mesh,lod,strip,phase,root,angle,reach,height,drop,width,twist):
    out = axis(angle)
    side = axis(angle+pi/2)
    # Sample the same arch at every distance. Avoid integrating in steps
    # whose length changes with the tessellation.
    points,widths,directions,weights = [],[],[],[]
    for t in np.linspace(0.,1.,(5,4,3)[lod]):
        points.append(root+out*reach*t*(.34+.66*t)+UP*height*t*(1+drop*(1-t)))
        directions.append(side*cos(t*twist)+out*sin(t*twist))
        widths.append(width*(1.-t**2.4)*(.82 if t==0 else 1.))
        weights.append(t*t)
    ribbon(mesh,points,widths,directions,strip,phase,weights,lod==0)


def spike(mesh,lod,strips,phase,angle,length,reach,lean):
    """A bent straw with alternate grain clusters and a tapering terminal awn."""
    out,side = axis(angle),axis(angle+pi/2)
    root = out*.026
    stem = [root+UP*length*t+out*reach*t*(.25+.75*t) for t in (0.,.5,1.)]
    across = axis(angle+1.12)
    # The top stem edge and the ear have the same position, width and motion.
    tip = stem[-1]
    direction = nrm(UP+out*lean)
    delta = direction*.118
    weight = lambda t: .76+.24*t
    stations = ((0.,.5,1.),(0.,.5,1.),(0.,1.))[lod]
    centers = [stem[round(2*t)] for t in stations]+[tip+delta*t for t in (.5,1.)]
    widths = [.0048-.001*t for t in stations]+[(.009,.019,.022)[lod],0.]
    ribbon(mesh,centers,widths,[side]+[across]*(len(centers)-1),strips[2],phase,
           [.76*t*t for t in stations]+[weight(.5),1.])
    if lod:
        return
    for i in range(9):
        t = .055+i*.069
        start = tip+delta*t
        flank = side*cos(i*2.61)+out*sin(i*2.61)
        end = start+direction*.028+flank*(.012-.006*t)
        head = [start,start*.54+end*.46,end]
        rib = nrm(np.cross(flank,direction))
        ribbon(mesh,head,[.002,.008,0.],[rib]*3,strips[3],phase,
               [weight(t),weight(t+.11),weight(t+.2)])
        ribbon(mesh,[end,end+direction*.016+flank*.006],[.0014,0.],[rib]*2,
               strips[3],phase,[weight(t+.2),weight(t+.36)])


def build(name,lod,material,strips):
    kind = int(name[-1])-1
    rng = random.Random(732+kind)
    mesh = MeshB()
    clumps = (18,18,20)[kind]
    total = (46,50,52)[kind]
    scale = (.41,.72,.27)[kind]
    radius = (.10,.12,.155)[kind]
    for i in range(clumps):
        angle = 2.39996*i+rng.uniform(-.12,.12)
        age = ((i*7)%clumps)/(clumps-1)
        root = axis(angle)*radius*(.22+.78*age)
        reach = (.07+.19*age)*rng.uniform(.85,1.16)*(1.,1.63,.83)[kind]
        height = scale*(.96-.73*age)*rng.uniform(.80,1.12)
        drop = .14+age*2.05
        twist = rng.uniform(-1.06,1.06)
        width = rng.uniform(.0075,.0115)*(1.,1.17,.83)[kind]
        dry = rng.random() < (.14,.20,.32)[kind]
        strip = strips[rng.choice((2,3) if dry else (0,1))]
        phase = (i+1)/64
        group = 2+int(i<total-2*clumps)
        # Retain one full-height blade per group. Two shorter neighbours
        # merge into slightly broader ribbons in the distance.
        for j in range(group):
            fan = (0.,-.23,.27)[j]
            size = (1.,.86,.68)[j]
            if j>=3-lod:
                continue
            spread = (1.,1.38 if group==3 else 1.17,2.56 if group==3 else 2.07)[lod]
            leaf(mesh,lod,strip,phase,root+axis(angle+pi/2)*fan*.055,angle+fan,
                 reach*size,height*size,drop,width*spread*(1.-j*.09),twist+fan)
    for i in range((8,8,12)[kind]):
        a = tau*i/9+rng.uniform(-.28,.28)
        run = rng.uniform(.09,.21)
        # Keep the furthest strand so the bounds never shift the living blades.
        if (lod==1 and i not in (0,2,3,6,8,9)) or (lod==2 and i%3):
            continue
        base = axis(a)*.026
        crest = base+axis(a)*run*.48+UP*.019
        tip = base+axis(a)*run+UP*.007
        ribbon(mesh,[base,crest,tip],[.007,.009,0.],[axis(a+pi/2)]*3,
               strips[3],(i+28)/64,[0.,0.,0.])
    if kind==1:
        for i in range(6):
            spike(mesh,lod,strips,(i+48)/64,i*2.39996,
                  rng.uniform(.65,.92),rng.uniform(.08,.23),rng.uniform(.28,.68))
    xyz = np.asarray(mesh.v)
    factor = np.array(SIZE[name])/np.ptp(xyz,0)
    mesh.v = list((xyz-xyz.min(0))*factor-np.array(SIZE[name])*[.5,.5,0])
    mesh.n = [nrm(n/factor) for n in mesh.n]
    return mesh.build(f'{name}_LOD{lod}',[material])
