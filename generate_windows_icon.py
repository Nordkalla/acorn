from pathlib import Path
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QImage, QPainter
from PySide6.QtCore import Qt, QBuffer, QIODevice
from PySide6.QtSvg import QSvgRenderer
import struct

app = QApplication([])

root = Path(__file__).resolve().parent
renderer = QSvgRenderer(str(root / "assets/acorn.svg"))

assert renderer.isValid(), "Invalid acorn SVG"

sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
images = []

for size in sizes:
    image = QImage(
        size, size,
        QImage.Format.Format_ARGB32
    )

    image.fill(Qt.GlobalColor.transparent)

    painter = QPainter(image)
    painter.setRenderHint(
        QPainter.RenderHint.Antialiasing
    )
    renderer.render(painter)
    painter.end()

    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)

    assert image.save(buffer, "PNG")

    images.append((size, bytes(buffer.data())))

    print(f"PASS: {size}x{size} icon")

header = struct.pack("<HHH", 0, 1, len(images))
offset = 6 + 16 * len(images)

directory = bytearray()
payload = bytearray()

for size, data in images:
    dimension = 0 if size == 256 else size

    directory.extend(
        struct.pack(
            "<BBBBHHII",
            dimension,
            dimension,
            0, 0, 1, 32,
            len(data),
            offset
        )
    )

    payload.extend(data)
    offset += len(data)

destination = root / "assets/acorn.ico"

destination.write_bytes(
    header + directory + payload
)

print()
print("Windows icon created:", destination)
print("The squirrel has acquired nine official sizes.")
