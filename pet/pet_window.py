from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QLabel, QWidget


class PetWindow(QWidget):
    """Small transparent window that displays the pet image."""

    def __init__(self) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        image_path = Path(__file__).parent / "sprites" / "snake.png"
        pixmap = QPixmap(str(image_path))
        if pixmap.isNull():
            raise FileNotFoundError(f"Could not load pet image: {image_path}")

        self.image = QLabel(self)
        self.image.setPixmap(
            pixmap.scaled(160, 160, Qt.AspectRatioMode.KeepAspectRatio,
                          Qt.TransformationMode.SmoothTransformation)
        )
        self.image.setFixedSize(self.image.pixmap().size())
        self.setFixedSize(self.image.size())
        self.image.move(0, 0)

        screen = self.screen()
        if screen is not None:
            area = screen.availableGeometry()
            self.move(area.right() - self.width() - 24,
                      area.bottom() - self.height() - 24)
