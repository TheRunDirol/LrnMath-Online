"""Exact square placements and quarter-circle data for a Fibonacci tiling."""

from dataclasses import dataclass
from math import atan2, degrees, sqrt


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

        placements.append(FibonacciSquare(index,side,x,y,x,y,0,90))

    # Pick each circle's corner and quarter so its endpoints meet the adjacent
    # squares' endpoints.  This also avoids relying on screen-coordinate angle
    # assumptions: the geometry is in Cartesian coordinates (Y upward).
    def corners(square):
        x,y,s=square.x,square.y,square.side
        return ((x,y),(x+s,y),(x+s,y+s),(x,y+s))

    def arc_options(square):
        x,y,s=square.x,square.y,square.side
        centers=((x,y),(x+s,y),(x+s,y+s),(x,y+s))
        for cx,cy in centers:
            endpoints=tuple(point for point in corners(square)
                            if abs((point[0]-cx)**2+(point[1]-cy)**2-s*s)<1e-9)
            if len(endpoints)==2:
                yield cx,cy,endpoints

    def angles(center,endpoints):
        values=[degrees(atan2(py-center[1],px-center[0]))%360 for px,py in endpoints]
        start,end=values
        if end-start>180:
            start,end=end,start+360
        elif start-end>180:
            end+=360
        elif end<start:
            start,end=end,start
        return round(start),round(end)

    def connect(index,incoming):
        square=placements[index]
        next_corners=set(corners(placements[index+1])) if index+1<len(placements) else None
        for cx,cy,endpoints in arc_options(square):
            if incoming is not None and incoming not in endpoints:
                continue
            outgoing=next(point for point in endpoints if point!=incoming) if incoming is not None else None
            if incoming is None:
                for candidate in endpoints:
                    if next_corners is None or candidate in next_corners:
                        result=connect(index+1,candidate) if index+1<len(placements) else []
                        if result is not None:
                            start,end=angles((cx,cy),(next(point for point in endpoints if point!=candidate),candidate))
                            return [(cx,cy,start,end)]+result
                continue
            if next_corners is not None and outgoing not in next_corners:
                continue
            if index+1<len(placements):
                result=connect(index+1,outgoing)
                if result is None:
                    continue
            else:
                result=[]
            start,end=angles((cx,cy),(incoming,outgoing))
            return [(cx,cy,start,end)]+result
        return None

    arcs=connect(0,None)
    if arcs is None:
        raise ValueError("Не удалось соединить четверти окружностей для заданной раскладки.")
    return [FibonacciSquare(square.index,square.side,square.x,square.y,*arc)
            for square,arc in zip(placements,arcs)]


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

