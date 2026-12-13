import os

# Must be set before any QApplication is created: tests don't open windows.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
