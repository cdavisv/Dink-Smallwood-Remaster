"""Arched deadwood and hooked prickles for the damage hedges of sequence 90."""
import math
import numpy as np
from bl_tree import nrm

# The renderer repeats each hedge by its bounds. Preserve the delivered
# envelopes in metres so a refit cannot change the number of sections.
ENVELOPE = {
    'SM_Veg_ThornBush_01': (3.944185734, 2.050049067, 1.628567815),
    'SM_Veg_ThornBush_02': (2.675088882, 1.383815169, 1.068494916),
}


def sample(path, segments, bend_weight):
    """Allocate more rings to bends while keeping both feet and the crown."""
    pts = path.copy()
    pts[0,2] = pts[-1,2] = 0
    pts[1:-1] = .16*pts[:-2] + .68*pts[1:-1] + .16*pts[2:]
    edges = np.diff(pts,axis=0)
    length = np.linalg.norm(edges,axis=1)
    bend = np.linalg.norm(np.diff(edges / length[:,None],axis=0),axis=1)
    weights = length + bend_weight * (np.r_[0,bend] + np.r_[bend,0])
    dist = np.r_[0,np.cumsum(weights)]
    high = np.argmax(pts[:,2])
    left = int(np.clip(round(segments*dist[high]/dist[-1]),2,segments-2))
    samples = np.r_[np.linspace(0,dist[high],left+1),np.linspace(dist[high],dist[-1],segments-left+1)[1:]]
    return np.array([np.interp(samples,dist,axis) for axis in pts.T]).T


def face(mb, indices, uvs):
    mb.faces.append(indices)
    mb.uv.append(uvs)
    mb.mat.append(0)


def root(mb, base, sides, first):
    # Both ends of a bramble enter the soil. Finish with flat cut faces.
    ring = list(range(base,base+sides))
    for i in ring:
        mb.v[i][2] = 0
        mb.n[i] = nrm(np.array([mb.n[i][0],mb.n[i][1],-.08]))
    if first:
        ring.reverse()
    uv = [(.5+.09*math.cos(k*math.tau/sides),.085+.06*math.sin(k*math.tau/sides))
          for k in range(sides)]
    for k in range(1,sides-1):
        face(mb,(ring[0],ring[k],ring[k+1]),(uv[0],uv[k],uv[k+1]))


def hook(mb, point, axis, out, r, length, phase, middle):
    # The shoulder starts inside the cane. The tapered point curls back
    # towards its root. Use one tip vertex so the end never reads as a tube.
    side = nrm(np.cross(out,axis))
    start = mb.nv()
    rings = [(point+out*r*.34, r*.81, r*.64, .31)]
    if not middle:
        rings.append((point+out*(r+.53*length)-axis*(.17*length),r*.43,r*.32,.49))
    for ring,(centre,wide,narrow,_) in enumerate(rings):
        for j in range(3):
            a = j*math.tau/3
            v = math.cos(a)*axis
            u = math.sin(a)*side
            mb.v.append(centre + v*wide + u*narrow)
            mb.n.append(nrm(v+u+out*((.22+.50*math.cos(a)) if ring else -.06)))
            mb.col.append((0,phase,0,0))
    face(mb,(start+2,start+1,start),((.28,.27),(.38,.27),(.34,.32)))
    tip = mb.nv()
    mb.v.append(point + out*(r+length) - axis*(.60*length))
    mb.n.append(nrm(out-axis*.35))
    mb.col.append((0,phase,0,0))
    for j in range(3):
        i,k = start+j,start+(j+1)%3
        a,b = .22+.16*j,.38+.16*j
        if not middle:
            face(mb,(i,k,k+3,i+3),((a,.31),(b,.31),(b,.49),(a,.49)))
            i += 3
            k += 3
        v = rings[-1][-1]
        face(mb,(i,k,tip),((a,v),(b,v),(.5*(a+b),.68)))


def cane(mb, path, r0, level, loop, dense, phase):
    if dense:
        segments = ((14,11,10) if loop else (10,8,6))[level]
        sides = (5,4,3)[level]
        hooks = 4 + int(phase>.52)
    else:
        segments = ((23,13,9) if loop else (17,10,7))[level]
        sides = (6,4,3)[level]
        hooks = 8
    # Keep the tallest arches round against the sky at eye level.
    crown = dense and level == 0
    if crown and np.max(path[:,2]) > 1.15:
        segments += 2
    pts = sample(path,segments,.36 if crown else .125)
    t = np.linspace(0,1,segments+1)
    # A stout woody base, a long taper and local swell around old buds.
    radii = r0 * (1.-.50*t + .21*np.exp(-12*t) + .10*np.cos(13*t+phase*math.tau))
    radii *= (1.02,1.09,1.28)[level]
    base = mb.nv()
    band = 'body' if phase>.45 else 'limb'
    mb.tube(pts,radii,sides,band,1,.49,wind=(0,phase,0,0),cap=False)
    root(mb,base,sides,True)
    root(mb,base+sides*segments,sides,False)
    if level==2:
        return
    for j in range(hooks):
        if level==1 and j%2:
            continue
        f = segments * (.13+.73*(j+.2*math.sin(j*2+phase*19))/(hooks-1))
        i = int(f)
        p = pts[i]+(f-i)*(pts[i+1]-pts[i])
        tangent = nrm(pts[i+1]-pts[i])
        lateral = nrm(np.cross(tangent,[0,0,1]))
        angle = phase*math.tau+2.4*j
        out = lateral*math.cos(angle) + np.cross(tangent,lateral)*math.sin(angle)
        r = radii[i]+(f-i)*(radii[i+1]-radii[i])
        length = .059+.037*(.5+.5*math.sin(8*j+phase*31))
        if p[2] < length+r+.08:
            continue
        hook(mb,p,tangent,out,r,length,phase,level==1)


def fit(mb, name):
    extent = np.array(ENVELOPE[name])
    xyz = np.asarray(mb.v)
    scale = extent/np.ptp(xyz,axis=0)
    xyz = (xyz-xyz.min(axis=0))*scale
    xyz[:,:2] -= extent[:2]/2
    mb.v = list(xyz)
    mb.n = [nrm(n/scale) for n in mb.n]
