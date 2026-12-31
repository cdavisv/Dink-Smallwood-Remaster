"""Sawn stumps. Keep the footprint, pivot and top of the original family placements."""
from math import cos, sin, pi, exp
import numpy as np
from bl_tree import MeshB, nrm

# Original near extents with deeper buried tips. Seat the trunk at zero, not at
# the lowest root tip or the centre of the slightly asymmetric root spread.
EXTENTS = {
    '01': ((-1.0571425, -1.254311, -.52), (1.241733, 1.363557, .5665534)),
    '02': ((-.700953, -.810700, -.52), (.667461, .855082, .4088397)),
}
UP = np.array([0., 0., 1.])


def radial(a):
    return np.array([cos(a), sin(a), 0.])


class Wood(MeshB):
    """Join rings by vertex index. The bark seam and cut have separate loop UVs."""
    def vertex(self, point, normal):
        self.v.append(point)
        self.n.append(nrm(normal))
        self.col.append((0, 0, 0, 0))
        return self.nv()-1

    def face(self, indices, uv, slot=0):
        self.faces.append(indices)
        self.uv.append(uv)
        self.mat.append(slot)

    def strip(self, bottom, top, low, high, width=1., offset=0.):
        n = len(bottom)
        for j in range(n):
            k = (j+1) % n
            u, v = offset + width*j/n, offset + width*(j+1)/n
            self.face((bottom[j],bottom[k],top[k],top[j]), ((u,low),(v,low),(v,high),(u,high)))

    def seal(self, ring, normal):
        center = self.vertex(np.mean([self.v[i] for i in ring], axis=0), normal)
        def uv(j):
            a = 2*pi*j/len(ring)
            return .5 + .08*cos(a), .4 + .08*sin(a)
        for j, i in enumerate(ring):
            self.face((center, i, ring[(j+1)%len(ring)]), ((.5,.4), uv(j), uv(j+1)))


def bole(mb, lod, radius, height, phase, roots):
    """A fluted base, raised broken bark lip and shallow dished end grain."""
    sides = (72, 48, 24)[lod]
    angles = [2*pi*j/sides for j in range(sides)]
    slope = radial(phase)*.092
    lean = radial(phase+1.1)*.061
    cap = nrm(UP-slope)

    def point(a, h):
        # The root shoulders carry up into the lower bark.
        rib = sum(exp((cos(a-r)-1)*19) for r in roots)
        wobble = .034*sin(3*a+phase+h) + .022*cos(7*a+h) + .011*sin(14*a+phase)
        rr = radius*(.944 + wobble + (.28 + .36*rib)*max(0, 1-h)**2)
        return lean*h*height + radial(a)*rr + UP*(height*h)

    def lip(a):
        loss = sum(exp((cos(a-phi)-1)*185) for phi in (phase, phase+1.9, phase+4.2))
        return .009 + .004*cos(11*a) + .003*sin(19*a) - .023*loss

    rings = ([0,.08,.18,.33,.51,.69,.83,.91], [0,.14,.35,.62,.83,.91], [0,.29,.61,.9])[lod]
    previous = None
    for h in [-.36/height]+rings+[1]:
        ring = []
        for a in angles:
            p = point(a,max(h,0))
            groove = nrm(point(a+.004,max(0,h))-point(a-.004,max(0,h)))
            normal = nrm(np.cross(groove,point(a,h+.01)-point(a,h)))
            if h < 0:
                p[2] = -.36
                normal = radial(a)
            else:
                p[2] += np.dot(p,slope)*h
            if h == 1:
                p[2] += lip(a)
                normal = nrm(normal+.45*cap)
            ring.append(mb.vertex(p,normal))
        v = max(.01,.082+.358*h)
        if previous is None:
            mb.seal(ring,-UP)
        else:
            mb.strip(previous,ring,old_v,v, width=.625, offset=.368)
        previous, old_v = ring, v

    # Keep the annual rings continuous across the entire cap. Pull the
    # rim inside the scan's bark margin to avoid sampling its square corners.
    center = lean*height + height*UP
    center[2] += np.dot(center,slope)
    rim = [point(a,1) for a in angles]
    uv = {}
    arc = previous
    for f in ([.969,.935,.90,.83,.67,.50,.32,.16], [.957,.90,.69,.42,.19], [.935,.84,.52])[lod]:
        inner = []
        for j,a in enumerate(angles):
            p = center + (rim[j]-center)*f
            p[2] = height + np.dot(slope,p) - .012*(1-f*f)
            p[2] += lip(a)*max(0,(f-.915)/.085) + .0016*sin(7*a+8*f)*f
            normal = cap + radial(a)*(-.23 if f>.91 else -.08*f)
            i = mb.vertex(p,normal)
            inner.append(i)
            uv[i] = (.5+.431*f*cos(a+phase), .5+.431*f*sin(a+phase))
        if arc is previous:
            mb.strip(arc,inner,.44,.46)
        else:
            for j in range(sides):
                k = (j+1)%sides
                face = (arc[j],arc[k],inner[k],inner[j])
                mb.face(face,tuple(uv[i] for i in face),1)
        arc = inner
    heart = mb.vertex(center-.012*UP,cap)
    for j,i in enumerate(arc):
        k = arc[(j+1)%sides]
        mb.face((heart,i,k),((.5,.5),uv[i],uv[k]),1)
    return point


def root(mb, lod, start, angle, length, thickness, bend, phase, fork=False):
    """The strand goes into the soil with a small buried end, even at distance."""
    out, side = radial(angle), radial(angle+pi/2)
    segments = ((7,5,4) if fork else (13,8,6))[lod]
    sides = ((8,6,4) if fork else (12,8,6))[lod]
    last = None
    for i in range(segments+1):
        t = i/segments
        wander = length*(bend*t*t + .052*t*sin(7*t+phase))
        width = thickness*(1-.86*t)*(1+.075*sin(14*t+phase))
        crown = (0 if fork else 1.33)*exp(-t*6)
        z = width*(.23+.68*crown) - .50*t**3.4
        p = start + out*(t*length) + side*wander + z*UP
        ring = []
        for j in range(sides):
            a = j*2*pi/sides
            offset = side*cos(a) + UP*sin(a)*(.92+crown*.47)
            normal = side*cos(a)+UP*sin(a)/(.92+crown*.47)
            rr = width*(1+.065*cos(3*a+t*5+phase))
            # Follow the descent of the root. Keep both end rings
            # transverse so the caps at the trunk and root tip face outward.
            incline = 1.7*t**2.4/length
            forward = (.14+crown*.45+incline*normal[2]) if 0 < i < segments else .14
            ring.append(mb.vertex(p+rr*offset, normal + out*forward))
        if last is None:
            mb.seal(ring,-out)
        else:
            mb.strip(last,ring,.265+.46*(i-1)/segments,.265+.46*t,
                     width=.32 if fork else .53, offset=.18+.15*cos(phase))
        last = ring
    mb.seal(last,out)


def shelf(mb, lod, point, a, h, r, phase):
    """Rounded shelf fungus. Its back is embedded and its underside is closed."""
    out, across = radial(a), radial(a+pi/2)
    c = point(a,h) + out*.12*r
    n = (20,12,8)[lod]
    rings = []
    uv = {}
    for scale,z,bias in ((.52,-.17,-1.),(.95,-.09,-.34),(1.,.015,.39),(.64,.155,1.)):
        ring = []
        for j in range(n):
            t = 2*pi*j/n
            lobe = 1+.08*cos(4*t+phase)+.042*sin(7*t)
            d = .83*cos(t)*out + sin(t)*across
            p = c + r*scale*lobe*d + UP*r*(z+.043*sin(t*3+phase)*scale)
            normal = nrm(d*(.39 if abs(bias)==1 else 1)+UP*bias)
            i = mb.vertex(p,normal)
            ring.append(i)
            uv[i] = (.5+scale*.34*cos(t), .5+scale*.34*sin(t))
        rings.append(ring)
    for lo,hi in zip(rings,rings[1:]):
        for j in range(n):
            k = (j+1)%n
            face = (lo[j],lo[k],hi[k],hi[j])
            mb.face(face,tuple(uv[i] for i in face),1)
    for ring,sign in [(rings[0],-1),(rings[-1],1)]:
        center = mb.vertex(c+UP*.21*r*sign,UP*sign)
        for j,i in enumerate(ring):
            k = ring[(j+1)%n]
            mb.face((center,i,k),((.5,.5),uv[i],uv[k]),1)


def build(name,lod,materials):
    big = name.endswith('01')
    radius, height, count, phase = (.27,.52,6,3.7) if big else (.21,.38,5,.68)
    rng = np.random.default_rng(61 if big else 67)
    mb = Wood()
    mb.keep_z = True
    angles = [(i+rng.uniform(-.21,.21))*2*pi/count+phase for i in range(count)]
    point = bole(mb,lod,radius,height,phase,angles)
    start = mb.nv()
    for i,angle in enumerate(angles):
        length = radius*rng.uniform(3.3,4.9)
        width = radius*rng.uniform(.37,.54)
        bend = rng.uniform(-.27,.27)
        seed = rng.uniform(0,2*pi)
        origin = radial(angle)*radius*.44
        root(mb,lod,origin,angle,length,width,bend,seed)
        if i%2==0:
            t = .34
            fork = origin+radial(angle)*length*t+radial(angle+pi/2)*length*(bend*t*t+.052*t*sin(7*t+seed))
            root(mb,lod,fork,angle+(.74 if bend<0 else -.74),.48*length,width*.44,-bend,seed+2,True)
    # Only the buried reach and spread of the roots set the overall XY box.
    # Match the same box at every level without moving the cut or the pivot.
    low,high = map(np.array,EXTENTS[name[-2:]])
    roots = np.array(mb.v[start:])
    scale = np.where(roots[:,:2]<0,low[:2]/roots.min(0)[:2],high[:2]/roots.max(0)[:2])
    roots[:,:2] *= scale
    for j,s in enumerate(scale):
        mb.n[start+j] = nrm(mb.n[start+j]/np.r_[s,1])
    for j,(angle,h,r) in enumerate([(2.65,.48,.32),(2.98,.66,.215),(2.42,.34,.19)][:3 if big else 2]):
        shelf(mb,lod,point,angle+phase,h,r*radius,phase+j)
    # On the plateau the downhill ground can be over 40 cm lower
    # at the end of a strand. Carry each root below that slope.
    roots[:,2] *= np.where(roots[:,2]<0,low[2]/roots[:,2].min(),1.)
    mb.v[start:start+len(roots)] = list(roots)
    gain = high[2]/max(v[2] for v in mb.v)
    for v in mb.v:
        if v[2]>0:
            v[2] *= gain
    return mb.build(f'{name}_LOD{lod}',materials)
