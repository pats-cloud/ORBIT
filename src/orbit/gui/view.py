"""QPainter orbital view: meters in the model, device-independent pixels here."""

from bisect import bisect_right
from math import atan2, cos, degrees, hypot, pi, radians, sin, sqrt
from pathlib import Path
from random import Random

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor, QFont, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient,
)
from PySide6.QtWidgets import QWidget

from orbit.dynamics import gravitational_acceleration
from orbit.physics import EARTH_MU_M3_S2, EARTH_RADIUS_M
from orbit.diagnostics import semi_major_axis
from orbit.state import SatelliteState
from orbit.gui import theme
from orbit.gui.model import Camera, Trajectory, apsides


# Give low orbits a common scale so editing altitude moves the satellite
# against a fixed Earth. Larger trajectories still fit with some margin.
LOW_ORBIT_EXTENT_M = 9_000_000


# Original, deliberately simplified coastline sketches (longitude, latitude).
# They are decorative orientation cues, never a ground-track data source.
COASTLINES = (
    ((-17, 35), (-6, 36), (10, 37), (25, 32), (32, 31), (35, 22), (43, 12),
     (51, 12), (42, -1), (40, -12), (35, -25), (20, -35), (12, -18),
     (9, 2), (-1, 5), (-10, 5), (-17, 15), (-17, 35)),
    ((-10, 36), (-9, 44), (-1, 49), (6, 54), (8, 58), (20, 70), (32, 70),
     (40, 60), (60, 70), (95, 75), (130, 60), (145, 50), (130, 32),
     (120, 20), (105, 10), (100, 1), (90, 22), (80, 8), (70, 24),
     (57, 25), (50, 12), (43, 15), (35, 30), (26, 40), (15, 45), (10, 36), (-10, 36)),
    ((-81, 12), (-68, 11), (-60, 7), (-50, 2), (-35, -6), (-40, -22),
     (-52, -34), (-66, -55), (-74, -45), (-76, -15), (-81, 0), (-81, 12)),
    ((-166, 60), (-140, 70), (-110, 73), (-80, 63), (-53, 52), (-65, 45),
     (-81, 25), (-87, 21), (-83, 9), (-99, 18), (-114, 30), (-130, 50), (-166, 60)),
    ((47, -13), (50, -17), (47, -25), (44, -24), (44, -18), (47, -13)),
    ((-8, 50), (-5, 58), (0, 58), (2, 52), (-8, 50)),
)


class OrbitLogo(QWidget):
    """Original ring-and-spacecraft mark; no corporate branding."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(44, 44)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(theme.ACCENT), 1.5))
        painter.drawEllipse(QPointF(22, 22), 11, 11)
        painter.translate(22, 22)
        painter.rotate(-35)
        painter.drawEllipse(QRectF(-20, -8, 40, 16))
        painter.setBrush(QColor(theme.TEXT))
        painter.drawEllipse(QPointF(19, 0), 3, 3)
        painter.end()


class OrbitalView(QWidget):
    """Earth-centered, equal-scale orbital plane with a cached Earth texture."""

    def __init__(self):
        super().__init__()
        # Diagnostics can expand below the view on short laptop displays.
        # A flexible minimum prevents the canvas from overlapping its footer.
        self.setMinimumSize(300, 60)
        self.setAccessibleName("Orbital view; simulated Earth-centered position")
        self.trajectory: Trajectory | None = None
        self.state: SatelliteState | None = None
        self.time = 0.0
        self.impacted = False
        self.mode = "Realistic"
        self.show_vectors = False
        self.zoom = 1.0
        self.extent = LOW_ORBIT_EXTENT_M
        self.earth_image = QPixmap(str(Path(__file__).parent / "assets" / "earth_nasa.jpg"))
        self._earth_key = None
        self._earth_cache = QPixmap()
        self._path_key = None
        self._points = []
        self._times = []
        self._predicted = QPainterPath()
        random = Random(26)
        self.stars = [(random.random(), random.random(), random.randint(30, 95))
                      for _ in range(130)]

    def set_trajectory(self, trajectory: Trajectory) -> None:
        self.trajectory = trajectory
        farthest = max(state.radius() for _, state in trajectory.result.states)
        self.extent = max(LOW_ORBIT_EXTENT_M, farthest + 500_000)
        self._path_key = None
        self.reset_camera()

    def set_frame(self, time: float, state: SatelliteState, impacted: bool) -> None:
        self.time, self.state, self.impacted = time, state, impacted
        self.update()

    def set_mode(self, mode: str) -> None:
        self.mode = mode
        self.update()

    def zoom_by(self, factor: float) -> None:
        self.zoom = min(8.0, max(0.35, self.zoom * factor))
        self.update()

    def reset_camera(self) -> None:
        self.zoom = 1.0
        self.update()

    def wheelEvent(self, event):
        self.zoom_by(1.15 if event.angleDelta().y() > 0 else 1 / 1.15)
        event.accept()

    def _project(self, longitude, latitude, center, radius):
        """Orthographic decorative globe at 20 E, 15 N, not the orbital frame."""
        lon, lat, tilt = radians(longitude - 20), radians(latitude), radians(15)
        x = cos(lat) * sin(lon)
        y = cos(tilt) * sin(lat) - sin(tilt) * cos(lat) * cos(lon)
        visible = sin(tilt) * sin(lat) + cos(tilt) * cos(lat) * cos(lon) >= 0
        return QPointF(center.x() + radius * x, center.y() - radius * y), visible

    def _geography(self, painter, center, radius, technical):
        def curve(coordinates, fill=False):
            path = QPainterPath()
            previous_visible = False
            all_visible = True
            for longitude, latitude in coordinates:
                point, visible = self._project(longitude, latitude, center, radius)
                all_visible = all_visible and visible
                if visible:
                    if previous_visible:
                        path.lineTo(point)
                    else:
                        path.moveTo(point)
                previous_visible = visible
            painter.setBrush(QColor("#132C39" if technical else "#4B6255")
                             if fill and all_visible else Qt.BrushStyle.NoBrush)
            painter.drawPath(path)

        painter.setPen(QPen(QColor("#254653" if technical else "#637F73"), 0.9))
        for outline in COASTLINES:
            curve(outline, fill=True)
        if technical:
            painter.setPen(QPen(QColor("#1C3546"), 0.7))
            for latitude in range(-60, 90, 30):
                curve([(longitude, latitude) for longitude in range(-180, 181, 3)])
            for longitude in range(-180, 180, 30):
                curve([(longitude, latitude) for latitude in range(-90, 91, 3)])

    def _earth(self, painter, center, radius):
        # Rasterize only when mode, size, texture, or display density changes.
        # Cap cache resolution when zoomed in; QPainter clips to the viewport.
        size = min(2400, max(4, round(2 * radius)))
        density = self.devicePixelRatioF()
        key = (size, self.mode, density, self.earth_image.isNull())
        if key != self._earth_key:
            pixmap = QPixmap(round(size * density), round(size * density))
            pixmap.setDevicePixelRatio(density)
            pixmap.fill(Qt.GlobalColor.transparent)
            earth = QPainter(pixmap)
            earth.setRenderHint(QPainter.RenderHint.Antialiasing)
            earth.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            rect = QRectF(0, 0, size, size)
            clip = QPainterPath()
            clip.addEllipse(rect)
            earth.setClipPath(clip)
            technical = self.mode == "Technical"
            earth.fillRect(rect, QColor("#091823" if technical else "#15384B"))
            if not technical and not self.earth_image.isNull():
                # The original 1024 image has a black margin around the disk.
                # Map its visible disk to Earth's physical radius, not the frame.
                earth.drawPixmap(rect, self.earth_image, QRectF(114, 114, 796, 796))
            else:
                self._geography(earth, rect.center(), size / 2, technical)
                if not technical:
                    shade = QRadialGradient(size * .35, size * .3, size * .8)
                    shade.setColorAt(0, QColor(160, 200, 220, 25))
                    shade.setColorAt(1, QColor(0, 6, 15, 145))
                    earth.fillRect(rect, shade)
            earth.end()
            self._earth_cache, self._earth_key = pixmap, key
        halo = QRadialGradient(center, radius * 1.035)
        halo.setColorAt(0, QColor(50, 160, 220, 0))
        halo.setColorAt(.955, QColor(50, 160, 220, 0))
        halo.setColorAt(.97, QColor(70, 175, 230, 70))
        halo.setColorAt(1, QColor(50, 160, 220, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(halo)
        painter.drawEllipse(center, radius * 1.035, radius * 1.035)
        painter.drawPixmap(QRectF(center.x() - radius, center.y() - radius,
                                  radius * 2, radius * 2), self._earth_cache,
                           QRectF(0, 0, self._earth_cache.width(), self._earth_cache.height()))
        painter.setPen(QPen(QColor("#305A70"), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(center, radius, radius)

    def _paths(self, painter, camera):
        if self.trajectory is None:
            return
        key = (id(self.trajectory), camera)
        if key != self._path_key:
            samples = self.trajectory.result.states
            stride = max(1, (len(samples) - 1) // 2400 + 1)
            selected = list(samples[::stride])
            if selected[-1][0] != samples[-1][0]:
                selected.append(samples[-1])
            self._times = [time for time, _ in selected]
            self._points = [QPointF(*camera.to_screen(state.x, state.y))
                            for _, state in selected]
            # One numerical revolution avoids overlapping dashes from repeated
            # orbits. Traveled history still includes the entire mission.
            axis = semi_major_axis(self.trajectory.initial)
            prediction_end = self.trajectory.duration
            if axis is not None:
                prediction_end = min(prediction_end, 2 * pi * sqrt(axis**3 / EARTH_MU_M3_S2))
            self._predicted = QPainterPath(self._points[0])
            for time, point in zip(self._times[1:], self._points[1:]):
                if time > prediction_end:
                    break
                self._predicted.lineTo(point)
            endpoint = self.trajectory.state_at(prediction_end)
            self._predicted.lineTo(QPointF(*camera.to_screen(endpoint.x, endpoint.y)))
            self._path_key = key
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor("#476A83"), 1.2, Qt.PenStyle.DashLine))
        painter.drawPath(self._predicted)
        traveled = QPainterPath(self._points[0])
        count = bisect_right(self._times, self.time)
        for point in self._points[1:count]:
            traveled.lineTo(point)
        if self.state:
            traveled.lineTo(QPointF(*camera.to_screen(self.state.x, self.state.y)))
        painter.setPen(QPen(QColor(theme.ACCENT), 1.8))
        painter.drawPath(traveled)

    def _arrow(self, painter, start, dx, dy, color, length):
        magnitude = hypot(dx, dy)
        if magnitude == 0:
            return
        ux, uy = dx / magnitude, -dy / magnitude
        end = start + QPointF(ux * length, uy * length)
        painter.setPen(QPen(QColor(color), 1.8))
        painter.drawLine(start, end)
        for sign in (-1, 1):
            painter.drawLine(end, end - QPointF(ux * 8 - sign * uy * 4,
                                                uy * 8 + sign * ux * 4))

    def _launch_altitude(self, painter, camera, point):
        """Dimension the true gap from the surface to the +x launch point."""
        if self.height() < 170 or point.x() > self.width() - 30:
            return
        surface = QPointF(*camera.to_screen(EARTH_RADIUS_M, 0))
        baseline = point.y() + 32
        painter.save()
        painter.setPen(QPen(QColor(theme.SECONDARY), 1, Qt.PenStyle.DotLine))
        for start in (surface, point):
            painter.drawLine(start, QPointF(start.x(), baseline))
        painter.setPen(QPen(QColor(theme.ACCENT), 1.3))
        painter.drawLine(QPointF(surface.x(), baseline), QPointF(point.x(), baseline))
        for x in (surface.x(), point.x()):
            painter.drawLine(QPointF(x, baseline - 4), QPointF(x, baseline + 4))
        km = self.state.altitude() / 1000
        distance = f"{km:,.3f}".rstrip("0").rstrip(".")
        caption = f"{distance} km"
        width = painter.fontMetrics().horizontalAdvance(caption)
        x = min(point.x() + 10, self.width() - width - 12)
        y = baseline + (5 if x > point.x() else 20)
        painter.drawText(QPointF(x, y), caption)
        painter.restore()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.fillRect(self.rect(), QColor(theme.BACKGROUND))
        for x, y, brightness in self.stars:
            painter.setPen(QColor(brightness, brightness + 8, brightness + 18))
            painter.drawPoint(QPointF(x * self.width(), y * self.height()))
        camera = Camera(self.width(), self.height(), self.extent, self.zoom)
        center = QPointF(*camera.to_screen(0, 0))
        self._paths(painter, camera)
        self._earth(painter, center, EARTH_RADIUS_M * camera.scale)

        painter.setFont(QFont("Consolas", 9))
        if self.trajectory:
            for name, x, y in apsides(self.trajectory.initial):
                point = QPointF(*camera.to_screen(x, y))
                painter.setPen(QPen(QColor(theme.SECONDARY), 1))
                painter.setBrush(QColor(theme.BACKGROUND))
                painter.drawEllipse(point, 3, 3)
                # Keep the label inside the viewport, including a right-side perigee.
                label_width = painter.fontMetrics().horizontalAdvance(name)
                label_x = point.x() - label_width - 10 if point.x() < center.x() else point.x() + 10
                label_x = min(self.width() - label_width - 12, max(12, label_x))
                painter.drawText(QPointF(label_x, point.y() - 10), name)
        if self.state:
            point = QPointF(*camera.to_screen(self.state.x, self.state.y))
            if self.impacted:
                painter.setPen(QPen(QColor(theme.CRITICAL), 2))
                painter.drawLine(point + QPointF(-6, -6), point + QPointF(6, 6))
                painter.drawLine(point + QPointF(-6, 6), point + QPointF(6, -6))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawEllipse(point, 12, 12)
            else:
                if self.time == 0:
                    self._launch_altitude(painter, camera, point)
                if self.show_vectors:
                    self._arrow(painter, point, self.state.vx, self.state.vy, theme.NOMINAL, 58)
                    self._arrow(painter, point, *gravitational_acceleration(self.state.x, self.state.y),
                                theme.WARNING, 44)
                painter.save()
                painter.translate(point)
                # Draw the arrays parallel to the local horizon. A fixed-size
                # symbol keeps altitude edits visible even in low orbits.
                painter.rotate(-degrees(atan2(self.state.y, self.state.x)))
                painter.setPen(QPen(QColor(theme.ACCENT), 1))
                painter.setBrush(QColor("#163F60"))
                painter.drawLine(QPointF(0, -9), QPointF(0, 9))
                for y in (-18, 7):
                    painter.drawRect(QRectF(-4, y, 8, 11))
                    painter.drawLine(QPointF(-4, y + 5.5), QPointF(4, y + 5.5))
                painter.setBrush(QColor(theme.TEXT))
                painter.drawRoundedRect(QRectF(-4, -5, 9, 10), 2, 2)
                painter.drawLine(QPointF(5, 0), QPointF(9, 0))
                painter.drawEllipse(QPointF(9, 0), 1.5, 1.5)
                painter.restore()
        painter.setFont(QFont("Segoe UI", 9))
        painter.setPen(QColor(theme.SECONDARY))
        if self.height() >= 240:
            painter.drawText(18, 25, "EARTH-CENTERED  /  ORBITAL PLANE")
        source = "NASA / Apollo 17" if self.mode == "Realistic" and not self.earth_image.isNull() else "Procedural Earth"
        painter.drawText(18, self.height() - 18, source + "  ·  Illustrative geography")
        scale_m = 1_000_000
        while scale_m * camera.scale > 120:
            scale_m /= 2
        while scale_m * camera.scale < 40:
            scale_m *= 2
        start = QPointF(self.width() - 150, self.height() - 40)
        painter.drawLine(start, start + QPointF(scale_m * camera.scale, 0))
        painter.drawText(QPointF(start.x(), start.y() - 8), f"{scale_m / 1000:g} km")
        painter.end()
