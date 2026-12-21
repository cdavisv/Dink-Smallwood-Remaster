"""Projection and installed height sampling shared by the fitted terrain kits."""


def cubic(p, q, r, s, t):
    return q + .5*t*((r-p)+t*((2*p-5*q+4*r-s)+t*(3*q-p-3*r+s)))


def ground(info, x, y):
    # Same clamped Catmull-Rom as DinkLandforms::SampleGrid, before conversion to centimetres.
    z = info['bed_mm']
    u, v = min(60., max(0., x*.1)), min(40., max(0., y*.1))
    i, j = min(59, int(u)), min(39, int(v))
    def row(k):
        a = z[min(40,max(0,k))]
        return cubic(a[max(0,i-1)],a[i],a[i+1],a[min(60,i+2)],u-i)
    return .001*cubic(row(j-1), row(j), row(j+1), row(j+2), v-j)


def position(info, x, y):
    a,b,c,d = [info['corners'][k] for k in ('nw','ne','sw','se')]
    x, y = x/600., y/400.
    def coord(i):
        return (a[i]*(1.-x)+b[i]*x)*(1.-y)+(c[i]*(1.-x)+d[i]*x)*y
    return coord(0), -coord(1)
