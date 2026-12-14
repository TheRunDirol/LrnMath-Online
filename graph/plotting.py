"""Numerical grids for live 2D and 3D plots."""
import numpy as np
import sympy as sp
from core.math_engine import X,Y,parse_expression

def sample_2d(source, low=-10.0, high=10.0, count=500):
    if not (-1e4 <= low < high <= 1e4) or not (20 <= count <= 10000): raise ValueError("Недопустимые границы графика.")
    expression=parse_expression(source)
    x=np.linspace(low,high,count); fn=sp.lambdify(X,expression,modules=["numpy"])
    with np.errstate(all="ignore"): y=np.asarray(fn(x))
    if y.ndim==0: y=np.full_like(x,y,dtype=float)
    y=np.broadcast_to(y,x.shape).astype(float,copy=True)
    y[~np.isfinite(y)]=np.nan
    try:
        singular=sp.singularities(expression,X).intersect(sp.Interval(low,high))
        if isinstance(singular,sp.FiniteSet):
            for point in singular:
                if point.is_real is not True or point.is_finite is not True:
                    continue
                location=float(point)
                if low <= location <= high:
                    # Break the polyline at the closest grid point even when
                    # the singularity lies between sampled coordinates.
                    y[int(np.argmin(np.abs(x-location)))]=np.nan
    except (NotImplementedError,ValueError,TypeError,OverflowError):
        # Some functions have non-finite symbolic singularity sets; sampled
        # NaN/inf values still break those branches safely.
        pass
    return x,y

def sample_3d(source, low=-5.0, high=5.0, count=80, x_range=None, y_range=None):
    if not (-1e3 <= low < high <= 1e3) or not (10 <= count <= 500): raise ValueError("Недопустимые границы поверхности.")
    x_limits=x_range or (low,high); y_limits=y_range or (low,high)
    if not (-1e3 <= x_limits[0] < x_limits[1] <= 1e3 and -1e3 <= y_limits[0] < y_limits[1] <= 1e3):
        raise ValueError("Недопустимые границы поверхности.")
    x_coords=np.linspace(*x_limits,count); y_coords=np.linspace(*y_limits,count); x,y=np.meshgrid(x_coords,y_coords); fn=sp.lambdify((X,Y),parse_expression(source),modules=["numpy"])
    with np.errstate(all="ignore"): z=np.asarray(fn(x,y))
    if z.ndim==0: z=np.full_like(x,z,dtype=float)
    z=np.broadcast_to(z,x.shape).astype(float,copy=True); z[~np.isfinite(z)]=np.nan
    return x,y,z
