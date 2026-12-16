"""A small keyboard-playable Fibonacci merge game (not classic 2048)."""
import random
from ui.i18n import message
from PySide6.QtCore import QEasingCurve, QParallelAnimationGroup, QPropertyAnimation, Qt
from PySide6.QtGui import QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication,QWidget,QVBoxLayout,QHBoxLayout,QGridLayout,QLabel,QPushButton,QFrame

class FibonacciGame(QWidget):
    TARGET=2584
    PAIRS={(1,1):2}
    _sequence=[1,2]
    for _ in range(18): _sequence.append(_sequence[-1]+_sequence[-2])
    for i in range(1,len(_sequence)-1): PAIRS[tuple(sorted((_sequence[i-1],_sequence[i])))]=_sequence[i+1]

    def __init__(self,db,on_xp_changed=None):
        super().__init__(); self.db=db; self.on_xp_changed=on_xp_changed; self.setFocusPolicy(Qt.FocusPolicy.StrongFocus); self.board=[[0]*4 for _ in range(4)]; self.score=0; self.best=0; self.labels=[]; self._animating=False; self._animation_group=None; self._spawn_animation=None; self._moving_tiles=[]
        saved=db.conn.execute("SELECT value FROM settings WHERE key='fib_best'").fetchone()
        if saved:
            try:self.best=int(saved[0])
            except ValueError:pass
        layout=QVBoxLayout(self); info=QHBoxLayout(); self.score_label=QLabel(); self.best_label=QLabel(); info.addWidget(self.score_label); info.addStretch(); info.addWidget(self.best_label); layout.addLayout(info)
        self.grid=QGridLayout(); self.grid.setSpacing(8)
        for r in range(4):
            row=[]
            for c in range(4):
                tile=QLabel(); self._set_tile_font(tile); tile.setFocusPolicy(Qt.FocusPolicy.NoFocus); tile.setAlignment(Qt.AlignmentFlag.AlignCenter); tile.setFixedSize(92,78); self.grid.addWidget(tile,r,c); row.append(tile)
            self.labels.append(row)
        layout.addLayout(self.grid); layout.setAlignment(self.grid,Qt.AlignmentFlag.AlignHCenter)
        self.status=QLabel(""); self.status.setWordWrap(True); layout.addWidget(self.status)
        buttons=QHBoxLayout()
        for text,dx,dy in [("←",-1,0),("↑",0,-1),("↓",0,1),("→",1,0)]:
            b=QPushButton(text); b.setFocusPolicy(Qt.FocusPolicy.NoFocus); b.clicked.connect(lambda checked=False,x=dx,y=dy:self.perform_move(x,y)); buttons.addWidget(b)
        reset=QPushButton("Новая игра"); reset.setFocusPolicy(Qt.FocusPolicy.NoFocus); reset.clicked.connect(self.reset); buttons.addWidget(reset); layout.addLayout(buttons)
        hint=QLabel("Стрелки клавиатуры или кнопки перемещают поле. Сливаются только соседние числа Фибоначчи: 1+1=2, 1+2=3, 2+3=5 и далее."); hint.setWordWrap(True); hint.setObjectName("Muted"); layout.addWidget(hint)
        for key,dx,dy in [("Left",-1,0),("Right",1,0),("Up",0,-1),("Down",0,1)]:
            shortcut=QShortcut(QKeySequence(key),self); shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut); shortcut.activated.connect(lambda x=dx,y=dy:self.perform_move(x,y))
        self.reset()

    def keyPressEvent(self,event):
        moves={Qt.Key.Key_Left:(-1,0),Qt.Key.Key_Right:(1,0),Qt.Key.Key_Up:(0,-1),Qt.Key.Key_Down:(0,1)}
        if event.key() in moves: self.perform_move(*moves[event.key()]); event.accept()
        else: super().keyPressEvent(event)

    @staticmethod
    def _set_tile_font(widget):
        font=widget.font()
        if font.pointSize()<=0:font.setPointSize(17)
        widget.setFont(font)

    def showEvent(self,event):
        super().showEvent(event)
        self.setFocus(Qt.FocusReason.OtherFocusReason)

    def reset(self):
        self._stop_animations(); self.board=[[0]*4 for _ in range(4)]; self.score=0; self.status.setText(""); self.add_tile(); self.add_tile(); self.render(); self.setFocus()

    def add_tile(self):
        empty=[(r,c) for r in range(4) for c in range(4) if not self.board[r][c]]
        if empty:
            r,c=random.choice(empty); self.board[r][c]=1 if random.random()<.8 else 2
            return r,c
        return None

    @classmethod
    def merge_pair(cls,a,b):
        return cls.PAIRS.get(tuple(sorted((a,b)))) if a and b else None

    def _slide_with_sources(self,line):
        vals=[(value,coord) for value,coord in line if value]; out=[]; gained=0; i=0
        while i<len(vals):
            merged=self.merge_pair(vals[i][0],vals[i+1][0]) if i+1<len(vals) else None
            if merged is not None: out.append((merged,(vals[i][1],vals[i+1][1]))); gained+=merged; i+=2
            else: out.append((vals[i][0],(vals[i][1],))); i+=1
        # Every destination has the same shape: (value, source coordinates).
        # Empty destinations are explicit zero-value entries, never None.
        out.extend((0,()) for _ in range(4-len(out)))
        return out,gained

    def perform_move(self,dx,dy):
        if self._animating:return
        before=[row[:] for row in self.board]; target=[[0]*4 for _ in range(4)]; moves=[]; gained=0
        for fixed in range(4):
            coords=([(fixed,c) for c in range(4)] if dx<0 else [(fixed,c) for c in range(3,-1,-1)] if dx>0
                    else [(r,fixed) for r in range(4)] if dy<0 else [(r,fixed) for r in range(3,-1,-1)])
            result,points=self._slide_with_sources([(before[r][c],(r,c)) for r,c in coords]); gained+=points
            for coord,(value,sources) in zip(coords,result):
                if value==0:
                    if sources:raise ValueError("Пустая ячейка не может иметь исходные плитки")
                    continue
                if not sources:raise ValueError("Непустая ячейка должна ссылаться на исходные плитки")
                r,c=coord; target[r][c]=value
                moves.extend((source,coord,before[source[0]][source[1]]) for source in sources)
        if target==before:return
        self.board=target; self.score+=gained; self.best=max(self.best,self.score)
        self.db.conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('fib_best',?)",(str(self.best),)); self.db.conn.commit()
        self._animating=True; self.status.setText(""); self.render()
        try:
            destination_counts={}
            for _source,destination,_value in moves:destination_counts[destination]=destination_counts.get(destination,0)+1
            self._merge_destinations={cell for cell,count in destination_counts.items() if count>1}
            animated=[move for move in moves if move[0]!=move[1] or sum(1 for src,dst,_ in moves if dst==move[1])>1]
            touched={coord for source,destination,_value in animated for coord in (source,destination)}
            for r,c in touched:
                self.labels[r][c].hide()
            group=QParallelAnimationGroup(self); self._animation_group=group; self._moving_tiles=[]
            for (sr,sc),(dr,dc),value in animated:
                if not value:continue
                source=self.labels[sr][sc]; destination=self.labels[dr][dc]
                tile=QLabel(str(value),self); self._set_tile_font(tile); tile.setFocusPolicy(Qt.FocusPolicy.NoFocus); tile.setAlignment(Qt.AlignmentFlag.AlignCenter); tile.setGeometry(source.geometry()); tile.setStyleSheet(source.styleSheet()); tile.show(); tile.raise_(); self._moving_tiles.append(tile)
                animation=QPropertyAnimation(tile,b"geometry",group); animation.setDuration(165); animation.setEasingCurve(QEasingCurve.Type.OutCubic); animation.setStartValue(source.geometry()); animation.setEndValue(destination.geometry()); group.addAnimation(animation)
            group.finished.connect(lambda:self._run_animation_callback(self._finish_move))
            if group.animationCount():group.start()
            else:self._run_animation_callback(self._finish_move)
        except Exception:
            self._stop_animations(); self.render()
            raise

    def _run_animation_callback(self,callback):
        try:
            callback()
        except Exception:
            # Restore the board from the authoritative game matrix and release
            # the input lock if any animation stage fails.
            self._stop_animations(); self.render()
            raise

    def _finish_move(self):
        if self._animation_group:
            self._animation_group.deleteLater(); self._animation_group=None
        for tile in self._moving_tiles:tile.deleteLater()
        self._moving_tiles=[]
        self.render()
        if getattr(self,"_merge_destinations",None):
            group=QParallelAnimationGroup(self); self._animation_group=group
            for r,c in self._merge_destinations:
                label=self.labels[r][c]; target=label.geometry(); center=target.center()
                small=target.adjusted(target.width()//4,target.height()//4,-target.width()//4,-target.height()//4); small.moveCenter(center)
                label.hide(); tile=QLabel(label.text(),self); self._set_tile_font(tile); tile.setFocusPolicy(Qt.FocusPolicy.NoFocus); tile.setAlignment(Qt.AlignmentFlag.AlignCenter); tile.setStyleSheet(label.styleSheet()); tile.setGeometry(small); tile.show(); tile.raise_(); self._moving_tiles.append(tile)
                animation=QPropertyAnimation(tile,b"geometry",group); animation.setDuration(120); animation.setEasingCurve(QEasingCurve.Type.OutBack); animation.setStartValue(small); animation.setEndValue(target); group.addAnimation(animation)
            group.finished.connect(lambda:self._run_animation_callback(self._finish_merge_pop)); group.start(); return
        self._after_movement()

    def _finish_merge_pop(self):
        if self._animation_group:self._animation_group.deleteLater(); self._animation_group=None
        for tile in self._moving_tiles:tile.deleteLater()
        self._moving_tiles=[]; self._merge_destinations=set(); self._after_movement()

    def _after_movement(self):
        new_cell=self.add_tile(); self.render()
        if new_cell:
            label=self.labels[new_cell[0]][new_cell[1]]; target=label.geometry(); center=target.center(); small=target.adjusted(target.width()//3,target.height()//3,-target.width()//3,-target.height()//3); small.moveCenter(center)
            label.hide(); tile=QLabel(label.text(),self); self._set_tile_font(tile); tile.setFocusPolicy(Qt.FocusPolicy.NoFocus); tile.setAlignment(Qt.AlignmentFlag.AlignCenter); tile.setStyleSheet(label.styleSheet()); tile.setGeometry(small); tile.show(); tile.raise_(); self._moving_tiles.append(tile)
            animation=QPropertyAnimation(tile,b"geometry",self); animation.setDuration(130); animation.setEasingCurve(QEasingCurve.Type.OutBack); animation.setStartValue(small); animation.setEndValue(target); animation.finished.connect(lambda:self._run_animation_callback(self._spawn_finished)); self._spawn_animation=animation; animation.start()
        else:self._run_animation_callback(self._spawn_finished)

    def _spawn_finished(self):
        for tile in self._moving_tiles:tile.deleteLater()
        self._moving_tiles=[]
        animation=self._spawn_animation; self._spawn_animation=None
        if animation:animation.deleteLater()
        self._animating=False; self.render()
        if any(self.TARGET in row for row in self.board):
            rewarded=self.db.conn.execute("SELECT value FROM settings WHERE key='fib_rewarded'").fetchone()
            if not rewarded or rewarded[0]!="1":
                self.db.award_xp(100); self.db.conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('fib_rewarded','1')"); self.db.conn.commit()
                if self.on_xp_changed:self.on_xp_changed()
                self.status.setText("Цель 2584 достигнута! +100 XP за первую победу.")
            else:self.status.setText("Цель 2584 достигнута! Отличная работа.")
        elif not self._has_moves():self.status.setText("Ходов не осталось. Начните новую игру.")

    def _stop_animations(self):
        if self._animation_group:
            self._animation_group.stop(); self._animation_group.deleteLater(); self._animation_group=None
        if self._spawn_animation:
            self._spawn_animation.stop(); self._spawn_animation.deleteLater(); self._spawn_animation=None
        for tile in self._moving_tiles:tile.deleteLater()
        self._moving_tiles=[]; self._merge_destinations=set(); self._animating=False

    def _has_moves(self):
        for r in range(4):
            for c in range(4):
                if not self.board[r][c]:return True
                for dr,dc in ((1,0),(0,1)):
                    rr,cc=r+dr,c+dc
                    if rr<4 and cc<4 and self.merge_pair(self.board[r][c],self.board[rr][cc]) is not None:return True
        return False

    def render(self):
        self.score_label.setText(message("Очки: {score}",score=self.score)); self.best_label.setText(message("Рекорд: {score}",score=self.best))
        app=QApplication.instance(); light=bool(app and app.property("_lrnmath_theme")=="light")
        for r in range(4):
            for c in range(4):
                value=self.board[r][c]; label=self.labels[r][c]; label.setText(str(value) if value else ""); label.show()
                colors=({0:("#ebe6dc","#17242d"),1:("#dce9ed","#17242d"),2:("#b9e5e7","#14313a"),3:("#a9dfd4","#14372e"),5:("#beddb5","#193b28"),8:("#e7d69f","#3b3012"),13:("#efd0a0","#4b2f13"),21:("#e9b9a3","#4b241d"),34:("#d5b8d8","#3c2541"),55:("#b7c6e8","#25365c")}
                        if light else
                        {0:("#132238","#dbe8f7"),1:("#23455c","#ffffff"),2:("#1a7080","#ffffff"),3:("#168c82","#ffffff"),5:("#478957","#ffffff"),8:("#7e9b41","#ffffff"),13:("#c3913d","#17202b"),21:("#c47745","#ffffff"),34:("#aa6357","#ffffff"),55:("#846197","#ffffff")})
                bg,fg=colors.get(value,("#bec4e7","#24315a") if light else ("#5868aa","#ffffff"))
                border="#c9c1b7" if light else "#2b3d55"
                label.setStyleSheet(f"background:{bg};border:1px solid {border};border-radius:11px;font-size:23px;font-weight:700;color:{fg}")

