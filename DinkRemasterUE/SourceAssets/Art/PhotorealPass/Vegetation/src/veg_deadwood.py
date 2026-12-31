"""Sawn stumps and the fallen wood of sequence 91."""
from math import cos, sin, exp, tau

import numpy as np

from bl_tree import game_mat, nrm
from stump import Wood, UP

# Original LOD0 envelopes in metres. The runtime seats these by bounds.
SIZE = {
    'SM_Veg_FallenLog_01': (3.10983204, .82678312, .57935524),
    'SM_Veg_FallenBranch_Forked_01': (2.14890242, .83463138, .19121744),
    'SM_Veg_TwigCluster_01': (.83960956, .68684388, .21720402),
}


def mats():
    return [game_mat('MI_Veg_Deadwood', 'T_Veg_Deadwood'),
            game_mat('MI_Veg_DeadwoodEnd', 'T_Veg_DeadwoodEnd')]


def build_stump(name, lod):
    import stump
    return stump.build(name, lod, mats())


def finish(mb, name, lod):
    v = np.asarray(mb.v)
    size = np.array(SIZE[name])
    scale = size/np.ptp(v, axis=0)
    mb.v = list((v-v.min(0))*scale - size*[.5,.5,0])
    mb.n = [nrm(n/scale) for n in mb.n]
    mb.keep_z = True
    # Explicit ring winding also holds on the concave rim of the hollow.
    return mb.build(f'{name}_LOD{lod}', mats(), orient=False)


def end_grain(mb, outside, inside, outer, inner, sign):
    """Disc or annulus with a shared rim and separate end-grain UVs."""
    n = len(outside)

    def uv(j, r):
        return .5+r*cos(tau*j/n), .5+r*sin(tau*j/n)

    for j in range(n):
        k = (j+sign) % n
        ids = [outside[j], outside[k], inside[k]]
        coords = [uv(j,outer), uv(k,outer), uv(k,inner)]
        if inner:
            ids.append(inside[j])
            coords.append(uv(j,inner))
        mb.face(ids, coords, 1)


def snap(mb, ring, center, axis, sign, radius):
    """Short bevel from the bark to a ragged, solid break."""
    rim = []
    n = len(ring)
    for j, i in enumerate(ring):
        d = mb.v[i]-center
        p = center + .86*d + axis*sign*radius*(.07+.04*sin(3*tau*j/n))
        rim.append(mb.vertex(p, sign*axis+.2*mb.n[i]))
    end_grain(mb, ring, rim, .465, .398, sign)
    hub = mb.vertex(center+sign*axis*.03*radius, sign*axis)
    end_grain(mb, rim, [hub]*n, .398, 0., sign)


def limb(mb, lod, controls, phase, bare=False):
    """Cross sections in cm. Preserve every joint and both breaks at distance."""
    points = np.asarray(controls, float)
    radius = points[:,3]
    sides = ((16,10,6) if radius[0]>=4 else (10,7,5) if radius[0]>=1.6 else (7,5,4))[lod]
    axis = nrm(points[-1,:3]-points[0,:3])
    ref = np.eye(3)[np.argmin(abs(axis))]
    u = nrm(np.cross(ref,axis))
    v = np.cross(axis,u)
    widths = min(.53, .09*radius[0])
    offset = .37+(.62-widths)*(.5+.48*sin(phase))
    length = np.linalg.norm(np.diff(points[:,:3],axis=0),axis=1).sum()
    height = min(.208 if bare else .595, length*.005)
    base = .772 if bare else .128
    previous = None
    # One extra ring between joints near the camera softens straight runs.
    for i in range(len(points)-1):
        for f in ([0.,.5] if lod==0 else [0.])+([1.] if i==len(points)-2 else []):
            t = (i+f)/(len(points)-1)
            sample = points[i]*(1-f)+points[i+1]*f
            if f:
                left = points[max(0,i-1)]
                right = points[min(len(points)-1,i+2)]
                sample += .0625*(points[i]+points[i+1]-left-right)
            center, r = sample[:3], sample[3]
            # Compensate for silhouette loss on the coarsest polygon rings.
            r *= {4:1.14, 5:1.061, 6:1.032}.get(sides,1.)
            ring = []
            for j in range(sides):
                a = tau*j/sides
                radial = u*cos(a)+v*sin(a)
                rib = .046*sin(3*a+phase+t*2) + .032*cos(5*a-3*t)
                torn = (.14*sin(3*a+phase)+.22*cos(a+phase)+.16*sin(7*a)) if t in (0.,1.) else 0
                p = center + r*((1+rib)*radial+torn*axis)
                ring.append(mb.vertex(p, radial+axis*(.27 if t==1 else -.27 if t==0 else .04)))
            tex = base+height*t
            if previous is None:
                start = ring
            else:
                mb.strip(previous,ring,last,tex,widths,offset)
            previous, last = ring, tex
    snap(mb,start,points[0,:3],axis,-1,radius[0])
    snap(mb,ring,points[-1,:3],axis,1,radius[-1])


def hollow(mb, ring, center):
    """Fold the annulus back through the mouth into a tapering rot pocket."""
    n = len(ring)
    axis = np.array([1.,0.,0.])
    outer = [mb.v[i]-center for i in ring]
    prev = ring
    for depth, scale, bevel in ((1,.87,-1), (2,.56,-1), (5,.5,-.2),
                                (14,.44,0), (31,.36,0), (46,.18,-.5)):
        loop = []
        for j, d in enumerate(outer):
            a = tau*j/n
            r = scale*(1+(.02 if depth==1 else .115)*sin(5*a+depth*.05)+.034*sin(11*a))
            p = center + d*r + axis*(depth+.8*cos(7*a))
            normal = axis*bevel + nrm(d)*(.2 if depth==1 else -.45 if depth==2 else -1)
            loop.append(mb.vertex(p,normal))
        if depth<=2:
            end_grain(mb,prev,loop,.467 if depth==1 else .405,.405 if depth==1 else .255,-1)
        else:
            mb.strip(loop,prev,.15+depth*.01,.15+last*.01,.51,.455)
        prev, last = loop, depth
    back = mb.vertex(center+axis*51,-axis)
    end_grain(mb,prev,[back]*n,.16,0.,-1)


# Centre along the trunk, heading, half length and angular spread.
PEELS = ((.236,.82,.106,.044), (.541,2.24,.127,.041),
         (.82,1.1,.078,.057), (.69,-.21,.068,.038))


def scar(t, a):
    def distance(x, angle, width, spread):
        bend = .117*sin(24*t)+.054*sin(57*t+a)
        along = (t-x+.022*sin(11*a)+.012*cos(27*a))/width
        return along**2+(1-cos(a-angle+bend))/spread
    return min((distance(*patch),i) for i,patch in enumerate(PEELS))


def panel(mb, corners, coords, field, edges):
    """Cut along the irregular bark boundary. Both sides use each new vertex."""
    def emit(ids, uv, patch=None):
        if patch is None:
            tex = [(u,.04+.69*v) for u,v in uv]
        else:
            x,_,width,_ = PEELS[patch]
            tex = [(u,.878+.103*(v-x)/(width+.044)) for u,v in uv]
        mb.face(ids,tex)

    def cut(tri):
        skin,wood = [],[]
        for k,j in enumerate(tri):
            prev = tri[k-1]
            left,right = field[corners[prev]][0],field[corners[j]][0]
            if (left<1)!=(right<1):
                f = min(.92,max(.08,(1-left)/(right-left)))
                a,b = corners[prev],corners[j]
                edge = tuple(sorted((a,b)))
                if edge not in edges:
                    point = (1-f)*mb.v[a]+f*mb.v[b]
                    normal = nrm((1-f)*mb.n[a]+f*mb.n[b])
                    edges[edge] = mb.vertex(point+.52*normal,normal)
                coord = [(1-f)*x+f*y for x,y in zip(coords[prev],coords[j])]
                skin.append((edges[edge],coord))
                wood.append((edges[edge],coord))
            (wood if right<1 else skin).append((corners[j],coords[j]))
        if skin:
            emit(*zip(*skin))
        if wood:
            patch = min(field[corners[j]] for j in tri)[1]
            emit(*zip(*wood),patch)

    scores = [field[j] for j in corners]
    if min(scores)[0]>=1:
        emit(corners,coords)
    elif max(scores)[0]<1:
        emit(corners,coords,min(scores)[1])
    else:
        cut((0,1,2))
        cut((2,3,0))


def build_log(name, lod):
    mb = Wood()
    sides = (48,32,16)[lod]
    steps = (34,20,12)[lod]
    centers = []
    field, edges = {}, {}
    for i in range(steps+1):
        t = i/steps
        radius = 21-6*t+1.35*cos(12*t)+.57*sin(25*t)
        center = np.array([277*t, 7*sin(4*t-1), 17.4-4*t+1.75*sin(6*t)])
        centers.append(center)
        ring = []
        for j in range(sides):
            a = tau*j/sides
            angle = a+.034*sin(8*t+2*a)+.046*t
            radial = np.array([0.,cos(angle),sin(angle)])
            r = radius*(1+.05*cos(3*a+3*t)+.034*sin(7*a-4*t)+.018*sin(17*a+7*t))
            score = scar(t,a)
            r -= 1.73*max(0,min(1,1.83-1.1*score[0]))
            broken = 4+18*exp(9*(cos(a-1.08)-1))+10*exp(12*(cos(a-3.4)-1))
            x = (broken+3.3*cos(6*a)+2.6*sin(13*a)+1.7*cos(17*a))*t**10 + (1-t)**9*(1.2*sin(7*a)+2.5*cos(a))
            p = center + radial*r*[1,1,.9]+[x,0,0]
            if p[2]<3:
                p[2] = 3+.23*(p[2]-3)
            field[mb.nv()] = score
            ring.append(mb.vertex(p, radial+[.23 if i==steps else -.28 if i==0 else .02,0,0]))
        if i==0:
            first = ring
        else:
            for j in range(sides):
                k = (j+1)%sides
                # Put the longitudinal moss streak on the upper flank.
                u = (j/sides+.125)%1.
                v = u+1/sides
                corners = (prev[j],prev[k],ring[k],ring[j])
                if i==steps:
                    mb.face(corners,((u,.796),(v,.796),(v,.95),(u,.95)))
                else:
                    panel(mb,corners,((u,(i-1)/steps),(v,(i-1)/steps),(v,t),(u,t)),field,edges)
        prev = ring
    hollow(mb,first,centers[0])
    snap(mb,ring,np.mean([mb.v[j] for j in ring],axis=0),np.array([1.,0.,0.]),1,14.)
    limb(mb,lod,[(62,-1,25,9),(67,-1,35,7),(72,-3,41,4.9),(81,-7,48,4),(86,-11,56,3.3)],1)
    limb(mb,lod,[(148,15,19,8),(153,23,25,6),(157,34,30,4.3),(166,39,31,3.7)],3)
    limb(mb,lod,[(195,-1,19,8),(200,-10,25,6),(203,-18,32,4.6),
                 (212,-28,37,3.9),(217,-39,40,2.7)],5)
    limb(mb,lod,[(211,-27,37,2.9),(212,-30,42,1.9),(216,-32,47,1.3)],7,True)
    return finish(mb,name,lod)


def build_branch(name, lod):
    mb = Wood()
    # The bearing points are the heel, a knot under the fork and the long tip.
    limb(mb,lod,[(0,-15,6,6.6),(12,-14,6,6.1),(31,-8,8,5.6),(51,-6,12,5.2),
                 (63,-8,12,4.9),(84,-5,7,5.3),(95,0,5,6),(108,2,6,4.1),
                 (123,-3,6,3.6),(147,-8,9,3),(158,-8,8,2.6),(178,-15,5,2),
                 (193,-16,3,1.5),(211,-24,1,.82)],1)
    limb(mb,lod,[(92,-1,6,5.3),(100,7,7,4.3),(110,14,10,3.7),(124,19,14,3.1),
                 (141,27,13,2.8),(153,30,11,2.1),(169,38,6,1.6),(187,41,2,1)],2)
    limb(mb,lod,[(53,-6,12,3.8),(61,-14,14,2.8),(78,-26,13,2.1),(89,-29,10,1.7),
                 (102,-37,6,1.2),(114,-39,4,.7)],7)
    limb(mb,lod,[(147,-8,9,2.6),(157,-17,10,1.8),(166,-24,7,1.3),
                 (180,-29,4,.8),(186,-36,3,.44)],3)
    limb(mb,lod,[(124,19,14,2.3),(128,27,15,1.6),(142,38,16,1.1),(146,46,18,.6)],5)
    limb(mb,lod,[(155,31,11,1.85),(164,29,11,1.4),(178,21,9,.9),(195,19,5,.44)],8,True)
    limb(mb,lod,[(78,-26,13,1.5),(82,-34,15,.93),(88,-38,18,.48)],2)
    limb(mb,lod,[(31,-8,8,3.5),(34,-3,12,2.4),(36,1,16,1.8)],4)
    limb(mb,lod,[(178,-15,5,1.57),(187,-9,7,1.03),(197,-6,7,.58)],9)
    return finish(mb,name,lod)


def build_twigs(name, lod):
    mb = Wood()
    # Five separately grounded sticks. Branchlets stay attached even on the
    # coarse model and the two raised spurs break the profile from the side.
    limb(mb,lod,[(0,7,1.9,2),(11,12,2.4,1.8),(19,12,3.6,1.7),(34,20,4,1.5),
                 (43,22,2,1.4),(54,27,1.1,1.15),(70,28,2,.86),(83,33,4,.52)],5)
    limb(mb,lod,[(34,20,4,1.33),(39,29,7,1),(48,35,14,.75),(52,43,21,.43)],4)
    limb(mb,lod,[(54,27,1.1,1.05),(62,34,2,.8),(72,37,1,.52)],1,True)
    limb(mb,lod,[(16,61,1.36,1.5),(21,55,2,1.28),(26,40,3.5,1.15),(35,29,7,1),
                 (39,16,5,.85),(46,10,1,.56)],3,True)
    limb(mb,lod,[(26,40,3.5,1),(25,33,5,.75),(20,24,4,.48)],7)
    limb(mb,lod,[(22,0,1.3,1.38),(29,6,2,1.15),(40,8,2,1),(54,16,1,.78),
                 (65,17,1,.5)],2)
    limb(mb,lod,[(40,8,2,.92),(44,5,7,.78),(50,4,10,.55)],8)
    limb(mb,lod,[(78,62,1.25,1.43),(65,57,2,1.29),(53,46,5,1.09),(39,46,4,.82),
                 (31,40,1,.5)],6)
    limb(mb,lod,[(53,46,5,1),(50,38,8,.84),(42,31,10,.48)],2)
    limb(mb,lod,[(6,39,1.2,1.3),(13,32,2,1.15),(14,24,2,.86),(16,21,.8,.55)],8,True)
    return finish(mb,name,lod)


DEAD = {'SM_Veg_Stump_01': build_stump, 'SM_Veg_Stump_02': build_stump,
        'SM_Veg_FallenLog_01': build_log, 'SM_Veg_FallenBranch_Forked_01': build_branch,
        'SM_Veg_TwigCluster_01': build_twigs}


def build(name, lod):
    return DEAD[name](name, lod)
