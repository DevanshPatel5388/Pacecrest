"""The mirror camera. It runs only while the mirror is showing; no picture is kept."""
from PySide6.QtCore import QObject, Signal


class Camera(QObject):
    """Turns the default camera on and off and hands out frames."""
    frame = Signal(object)
    failed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.camera = None

    def start(self):
        """@return True when a camera was found."""
        try:
            from PySide6.QtMultimedia import (QCamera, QMediaCaptureSession, QMediaDevices, QVideoSink)
        except ImportError:
            self.failed.emit("Mirror needs the packages in requirements.txt")
            return False
        device = QMediaDevices.defaultVideoInput()
        if device.isNull():
            self.failed.emit("No camera found")
            return False
        self.session = QMediaCaptureSession(self)
        self.sink = QVideoSink(self)
        self.camera = QCamera(device, self)
        self.camera.errorOccurred.connect(
            lambda _, text: self.failed.emit(f"Camera unavailable \u2022 {text}"[:85]))
        self.session.setCamera(self.camera)
        self.session.setVideoSink(self.sink)
        self.sink.videoFrameChanged.connect(self.show)
        self.camera.start()
        return True

    def show(self, frame):
        if self.camera and frame.isValid():
            image = frame.toImage()
            if not image.isNull():
                self.frame.emit(image)

    def stop(self):
        """Release the camera so its light goes off."""
        if self.camera:
            self.camera.stop()
            for item in (self.camera, self.sink, self.session):
                item.deleteLater()
            self.camera = None
