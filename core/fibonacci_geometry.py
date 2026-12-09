"""Exact square placements and quarter-circle data for a Fibonacci tiling."""

from dataclasses import dataclass
from math import sqrt


@dataclass(frozen=True)
class FibonacciSquare:
    index: int
    side: int
    x: int
    y: int
    arc_center_x: int
    arc_center_y: int
    arc_start_deg: int
    arc_end_deg: int


def fibonacci_values(count):
    """Side lengths 1, 1, 2, 3, ... with positive count."""
    count=int(count)
    if count<1:
        raise ValueError("Количество квадратов должно быть не меньше одного.")
    values=[1,1]
    while len(values)<count:
        values.append(values[-1]+values[-2])
    return values[:count]


def fibonacci_squares(count):
    """Place adjoining squares in a deterministic right/up/left/down cycle."""
    values=fibonacci_values(count)
    placements=[]
    xmin=ymin=0
    xmax=ymax=values[0]
    for index,side in enumerate(values):
        if index==0:
            x=y=0
        else:
            direction=(index-1)%4
            if direction==0:      # east
                x,y=xmax,ymin
                xmax=x+side
            elif direction==1:    # north
                x,y=xmin,ymax
                ymax=y+side
            elif direction==2:    # west
                x,y=xmin-side,ymin
                xmin=x
            else:                 # south
                x,y=xmin,ymin-side
                ymin=y

        # Successive radii rotate counterclockwise; each new square begins
        # at the preceding endpoint with the same tangent.
        corner_x, corner_y, start = ((1, 1, 180), (0, 1, 270),
                                     (0, 0, 0), (1, 0, 90))[index % 4]
        placements.append(FibonacciSquare(index, side, x, y, x + corner_x * side,
                                          y + corner_y * side, start, start + 90))
    return placements


def fibonacci_rectangle(count):
    squares=fibonacci_squares(count)
    xmin=min(square.x for square in squares); ymin=min(square.y for square in squares)
    xmax=max(square.x+square.side for square in squares); ymax=max(square.y+square.side for square in squares)
    width=xmax-xmin; height=ymax-ymin
    ratio=max(width,height)/min(width,height)
    return {"x_min":xmin,"y_min":ymin,"x_max":xmax,"y_max":ymax,
            "width":width,"height":height,"ratio":ratio}


def golden_ratio():
    return (1+sqrt(5))/2

