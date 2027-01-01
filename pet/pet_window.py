from __future__ import annotations

import math
import random
from pathlib import Path

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QMouseEvent, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QWidget


BODY_LENGTH = 66.0
HEAD_RADIUS = 14.0
BODY_WIDTH = 18.0
MOVE_SPEED = 50.0


class FoodWindow(QWidget):
    """Tiny transparent, draggable window for the snake's fruit."""

    positionChanged = Signal(QPointF)

    def __init__(self) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(20, 20)
        self._drag_offset: QPoint | None = None
        self._limits = (0.0, 0.0, 0.0, 0.0)
        self.hide()

    def set_limits(self, left: float, top: float, right: float, bottom: float) -> None:
        self._limits = (left, top, right, bottom)

    def place(self, center: QPointF) -> None:
        self.move(round(center.x() - self.width() / 2),
                  round(center.y() - self.height() / 2))
        self.show()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt event name
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt event name
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            left, top, right, bottom = self._limits
            x = event.globalPosition().toPoint().x() - self._drag_offset.x()
            y = event.globalPosition().toPoint().y() - self._drag_offset.y()
            x = max(round(left - self.width() / 2),
                    min(round(right - self.width() / 2), x))
            y = max(round(top - self.height() / 2),
                    min(round(bottom - self.height() / 2), y))
            self.move(x, y)
            self.positionChanged.emit(QPointF(x + self.width() / 2,
                                              y + self.height() / 2))
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt event name
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = None
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt event name
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#14552f"), 1.5))
        painter.setBrush(QColor("#f45b6b"))
        painter.drawEllipse(QRectF(3, 5, 14, 13))
        painter.setPen(QPen(QColor("#14552f"), 1.5, Qt.PenStyle.SolidLine,
                            Qt.PenCapStyle.RoundCap))
        painter.drawLine(QPointF(10, 6), QPointF(11, 2))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#58c936"))
        painter.drawEllipse(QRectF(10, 1, 7, 4))


class PetWindow(QWidget):
    """A small Qt-drawn snake that wanders, eats, sleeps, and reacts to clicks."""

    def __init__(self) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        screen = self.screen()
        if screen is None:
            raise RuntimeError("No display screen is available")
        area = screen.availableGeometry()
        margin = max(42, math.ceil(HEAD_RADIUS + BODY_WIDTH / 2 + 4))
        self.left = float(area.left() + margin)
        self.right = float(area.right() - margin)
        self.top = float(area.top() + margin)
        self.bottom = float(area.bottom() - margin)

        self.head_position = QPointF((self.left + self.right) / 2,
                                     (self.top + self.bottom) / 2)
        self.heading = random.uniform(-math.pi, math.pi)
        self.target = self._random_target()
        self.speed = MOVE_SPEED
        self.food_window = FoodWindow()
        self.food_window.set_limits(self.left, self.top, self.right, self.bottom)
        self.food_window.positionChanged.connect(self._on_food_position_changed)
        self.food_position = QPointF()
        self._food_visible = False
        self._ticks_to_food = random.randint(80, 160)
        self.phase = 0.0
        self._ticks_to_hiss = 50
        self._hiss_frames = 0
        self._react_ticks = 0
        self._sleeping = False
        self._sleep_frame = 0

        head_art = Path(__file__).parent / "sprites" / "snake_click_head.svg"
        self._click_head = QSvgRenderer(str(head_art))
        if not self._click_head.isValid():
            raise ValueError(f"Could not load click head artwork: {head_art}")

        spacing = MOVE_SPEED * 0.05
        history_count = math.ceil(BODY_LENGTH / spacing)
        direction = QPointF(math.cos(self.heading), math.sin(self.heading))
        self.trail = [
            self.head_position - direction * (index * spacing)
            for index in range(history_count, -1, -1)
        ]

        self._set_window_bounds()
        self.show()

        self.movement_timer = QTimer(self)
        self.movement_timer.setInterval(50)  # 20 movement updates per second.
        self.movement_timer.timeout.connect(self._advance)
        self.movement_timer.start()

        self.sleep_schedule_timer = QTimer(self)
        self.sleep_schedule_timer.setSingleShot(True)
        self.sleep_schedule_timer.timeout.connect(self._start_sleep)
        self.sleep_schedule_timer.start(30_000)  # Short development sleep interval.

        self.sleep_animation_timer = QTimer(self)
        self.sleep_animation_timer.setInterval(500)  # Two gentle sleep frames per second.
        self.sleep_animation_timer.timeout.connect(self._advance_sleep)

        self.sleep_duration_timer = QTimer(self)
        self.sleep_duration_timer.setSingleShot(True)
        self.sleep_duration_timer.timeout.connect(self._wake_from_sleep)

    def _random_target(self) -> QPointF:
        return QPointF(random.uniform(self.left, self.right),
                       random.uniform(self.top, self.bottom))

    def _on_food_position_changed(self, position: QPointF) -> None:
        self.food_position = position

    def _spawn_food(self) -> None:
        point = self._random_target()
        for _ in range(12):
            if math.hypot(point.x() - self.head_position.x(),
                          point.y() - self.head_position.y()) >= 120:
                break
            point = self._random_target()
        self.food_position = point
        self._food_visible = True
        self.food_window.place(point)

    def _body_point(self, behind: float) -> tuple[QPointF, QPointF]:
        remaining = behind
        for index in range(len(self.trail) - 1, 0, -1):
            start, end = self.trail[index - 1], self.trail[index]
            dx, dy = end.x() - start.x(), end.y() - start.y()
            length = math.hypot(dx, dy)
            if length >= remaining and length > 0:
                tangent = QPointF(dx / length, dy / length)
                point = end - tangent * remaining
                if not self._sleeping:
                    envelope = math.sin(math.pi * behind / BODY_LENGTH)
                    wave = math.sin(self.phase - behind * 0.16) * 3.0 * envelope
                    point += QPointF(-tangent.y(), tangent.x()) * wave
                return point, tangent
            remaining -= length
        return self.trail[0], QPointF(math.cos(self.heading), math.sin(self.heading))

    def _body_points(self) -> list[QPointF]:
        count = 24
        return [
            self._body_point(BODY_LENGTH * index / count)[0]
            for index in range(count, 0, -1)
        ]

    def _set_window_bounds(self) -> None:
        points = [] if self._react_ticks else self._body_points()
        points.append(self.head_position)
        pad = 42 if self._react_ticks or self._sleeping else math.ceil(
            HEAD_RADIUS + BODY_WIDTH / 2 + 10
        )
        xs = [point.x() for point in points]
        ys = [point.y() for point in points]
        self._origin_x = math.floor(min(xs) - pad)
        self._origin_y = math.floor(min(ys) - pad)
        width = math.ceil(max(xs) + pad - self._origin_x)
        height = math.ceil(max(ys) + pad - self._origin_y)
        self.setGeometry(self._origin_x, self._origin_y, width, height)

    def _local(self, point: QPointF) -> QPointF:
        return QPointF(point.x() - self._origin_x, point.y() - self._origin_y)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt event name
        click = event.globalPosition()
        dx = click.x() - self.head_position.x()
        dy = click.y() - self.head_position.y()
        if math.hypot(dx, dy) > 0:
            self.heading = math.atan2(dy, dx)
        if self._sleeping:
            self._wake_from_sleep()
        else:
            self._react_ticks = 50  # 2.5 seconds at 20 timer ticks per second.
            self._hiss_frames = 0
            self._set_window_bounds()
            self.update()
        event.accept()

    def _wake_from_sleep(self) -> None:
        if not self._sleeping:
            return
        self._sleeping = False
        self.sleep_animation_timer.stop()
        self.sleep_duration_timer.stop()
        self.sleep_schedule_timer.start(30_000)
        self.movement_timer.start()
        self._react_ticks = 50
        self._hiss_frames = 0
        if self._food_visible:
            self.food_window.place(self.food_position)
        self._set_window_bounds()
        self.update()

    def _start_sleep(self) -> None:
        self._sleeping = True
        self._react_ticks = 0
        self._hiss_frames = 0
        self._sleep_frame = 0
        self.movement_timer.stop()
        self.heading = 0.0  # Sleep facing right, never upside down.
        sleep_head_x = min(self.right, max(self.head_position.x(),
                                           self.left + BODY_LENGTH + 42))
        sleep_y = max(self.top + 10, min(self.bottom - 10, self.head_position.y()))
        self.head_position = QPointF(sleep_head_x, sleep_y)
        segments = 32
        self.trail = []
        for index in range(segments + 1):
            progress = index / segments
            side = 1 if (index // 4) % 2 else -1
            zigzag = side * 7 * math.sin(math.pi * progress)
            self.trail.append(QPointF(
                sleep_head_x - BODY_LENGTH + BODY_LENGTH * progress,
                sleep_y + zigzag,
            ))
        if self._food_visible:
            self.food_window.hide()
        self.sleep_animation_timer.start()
        self.sleep_duration_timer.start(15_000)  # Wake automatically after fifteen seconds.
        self._set_window_bounds()
        self.update()

    def _advance_sleep(self) -> None:
        self._sleep_frame = (self._sleep_frame + 1) % 4
        self.update()

    def _draw_closed_eyes(self, painter: QPainter) -> None:
        eyes = ((-2.9, -4.1, 5.0, 6.6), (14.3, -5.1, 5.0, 6.6))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#5ccc3f"))
        for eye_x, eye_y, radius_x, radius_y in eyes:
            painter.drawEllipse(QPointF(eye_x, eye_y), radius_x + 0.4,
                                radius_y + 0.4)
        painter.setPen(QPen(QColor("#14532d"), 1.5, Qt.PenStyle.SolidLine,
                            Qt.PenCapStyle.RoundCap))
        for eye_x, eye_y, radius_x, _ in eyes:
            lid = QPainterPath(QPointF(eye_x - radius_x, eye_y + 1))
            lid.quadTo(QPointF(eye_x, eye_y - 2),
                       QPointF(eye_x + radius_x, eye_y + 1))
            painter.drawPath(lid)

    def _advance(self) -> None:
        if self._react_ticks:
            self._react_ticks -= 1
            if self._react_ticks:
                self._set_window_bounds()
                self.update()
                return

        if self._food_visible:
            self.target = self.food_position
            if math.hypot(self.target.x() - self.head_position.x(),
                          self.target.y() - self.head_position.y()) < 20:
                self.food_window.hide()
                self._food_visible = False
                self.speed = min(100.0, self.speed + 10.0)
                self._ticks_to_food = random.randint(80, 160)
                self.target = self._random_target()
        else:
            self._ticks_to_food -= 1
            if self._ticks_to_food <= 0:
                self._spawn_food()
                self.target = self.food_position
            elif math.hypot(self.target.x() - self.head_position.x(),
                            self.target.y() - self.head_position.y()) < 18:
                self.target = self._random_target()

        step = self.speed * self.movement_timer.interval() / 1000
        delta_x = self.target.x() - self.head_position.x()
        delta_y = self.target.y() - self.head_position.y()
        desired = math.atan2(delta_y, delta_x)
        turn = (desired - self.heading + math.pi) % (2 * math.pi) - math.pi
        self.heading += max(-0.075, min(0.075, turn))

        direction = QPointF(math.cos(self.heading), math.sin(self.heading))
        next_position = self.head_position + direction * step
        hit_edge = False
        if next_position.x() < self.left or next_position.x() > self.right:
            self.heading = math.pi - self.heading
            hit_edge = True
        if next_position.y() < self.top or next_position.y() > self.bottom:
            self.heading = -self.heading
            hit_edge = True
        if hit_edge:
            self.target = self._random_target()
            direction = QPointF(math.cos(self.heading), math.sin(self.heading))
            next_position = self.head_position + direction * step

        self.head_position = QPointF(
            max(self.left, min(self.right, next_position.x())),
            max(self.top, min(self.bottom, next_position.y())),
        )
        self.trail.append(self.head_position)
        if len(self.trail) > 40:
            self.trail.pop(0)

        self.phase += 0.22
        self._ticks_to_hiss -= 1
        if self._ticks_to_hiss <= 0:
            self._hiss_frames = 8
            self._ticks_to_hiss = 50
        elif self._hiss_frames:
            self._hiss_frames -= 1

        self._set_window_bounds()
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt event name
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        body = [] if self._react_ticks else [
            self._local(point) for point in self._body_points()
        ]
        head = self._local(self.head_position)

        if body:
            body_path = QPainterPath(body[0])
            for point in body[1:]:
                body_path.lineTo(point)
            painter.setPen(QPen(QColor("#14552f"), BODY_WIDTH,
                                Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                                Qt.PenJoinStyle.RoundJoin))
            painter.drawPath(body_path)
            painter.setPen(QPen(QColor("#58c936"), BODY_WIDTH - 5,
                                Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                                Qt.PenJoinStyle.RoundJoin))
            painter.drawPath(body_path)

            belly = QPainterPath()
            for index, point in enumerate(body):
                before = body[max(0, index - 1)]
                after = body[min(len(body) - 1, index + 1)]
                dx, dy = after.x() - before.x(), after.y() - before.y()
                length = math.hypot(dx, dy) or 1.0
                offset = QPointF(point.x() - dy / length * 4.0,
                                 point.y() + dx / length * 4.0)
                if index == 0:
                    belly.moveTo(offset)
                else:
                    belly.lineTo(offset)
            painter.setPen(QPen(QColor("#a7e7ad"), 3, Qt.PenStyle.SolidLine,
                                Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            painter.drawPath(belly)

            for behind in (22.0, 40.0, 56.0):
                spot, tangent = self._body_point(behind)
                center = self._local(spot)
                normal = QPointF(-tangent.y(), tangent.x())
                along = tangent * 3.0
                across = normal * 3.0
                diamond = QPolygonF([
                    center + along, center + across,
                    center - along, center - across,
                ])
                painter.setBrush(QColor("#2b9139"))
                painter.setPen(QPen(QColor("#14552f"), 1.2))
                painter.drawPolygon(diamond)

        painter.save()
        painter.translate(head)
        painter.rotate(math.degrees(self.heading))
        if self._react_ticks:
            self._click_head.render(painter, QRectF(-27, -24, 54, 48))
            elapsed_ticks = 50 - self._react_ticks
            if 7 <= elapsed_ticks % 12 < 10:
                self._draw_closed_eyes(painter)
            painter.restore()
            return

        if self._sleeping:
            self._click_head.render(painter, QRectF(-27, -24, 54, 48))
            self._draw_closed_eyes(painter)
            painter.setFont(QFont("Arial", 9, QFont.Weight.Bold))
            painter.setPen(QColor("#14532d"))
            rise = self._sleep_frame % 3
            painter.drawText(QPointF(22, -12 - rise * 2), "Z")
            painter.drawText(QPointF(29, -19 - rise * 2), "z")
            painter.restore()
            return

        painter.setBrush(QColor("#58c936"))
        painter.setPen(QPen(QColor("#14552f"), 3.5))
        painter.drawEllipse(QPointF(0, 0), HEAD_RADIUS, HEAD_RADIUS)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#a3e978"))
        painter.drawEllipse(QPointF(-4, -7), 5, 2.5)
        painter.setBrush(QColor("#121212"))
        painter.drawEllipse(QPointF(4, -5), 3.5, 5.0)
        painter.drawEllipse(QPointF(4, 5), 3.5, 5.0)
        painter.setBrush(QColor("white"))
        painter.drawEllipse(QPointF(5, -6), 1.3, 1.7)
        painter.drawEllipse(QPointF(5, 4), 1.3, 1.7)
        painter.setBrush(QColor("#ff8299"))
        painter.drawEllipse(QPointF(0, -10), 2.6, 1.8)
        painter.drawEllipse(QPointF(0, 10), 2.6, 1.8)
        painter.setPen(QPen(QColor("#14552f"), 1.8, Qt.PenStyle.SolidLine,
                            Qt.PenCapStyle.RoundCap))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if self._hiss_frames:
            progress = (8 - self._hiss_frames) / 7
            extension = 3 + 4 * math.sin(math.pi * progress)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#14552f"))
            painter.drawEllipse(QPointF(10, 0), 3.5, 3.0)
            tongue = QPainterPath(QPointF(11, 0))
            tongue.lineTo(11 + extension, 0)
            tongue.moveTo(11 + extension, 0)
            tongue.lineTo(12 + extension, -1.5)
            tongue.moveTo(11 + extension, 0)
            tongue.lineTo(12 + extension, 1.5)
            painter.setPen(QPen(QColor("#ff8299"), 2.5, Qt.PenStyle.SolidLine,
                                Qt.PenCapStyle.RoundCap))
            painter.drawPath(tongue)
        else:
            smile = QPainterPath(QPointF(6, -3))
            smile.quadTo(QPointF(10, 0), QPointF(6, 3))
            painter.drawPath(smile)
        painter.restore()
