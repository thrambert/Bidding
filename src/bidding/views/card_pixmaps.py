"""This module converts SVG files of playing cards into pixmaps."""

import xml.etree.ElementTree as ET
from copy import deepcopy
from functools import cache
from pathlib import Path

from bridgebots.deal import Card
from PyQt6.QtCore import QByteArray, QRectF, Qt
from PyQt6.QtGui import QPainter, QPixmap
from PyQt6.QtSvg import QSvgRenderer

from bidding.utils import Asset, MyFileAccessException

_SVG = "{http://www.w3.org/2000/svg}"
_HREF = "{http://www.w3.org/1999/xlink}href"
_USE_GEOMETRY = {_HREF, "x", "y", "width", "height", "transform"}


def flatten_svg(path: Path) -> bytes:
    """
    Returns SVG in which each <use> is replaced by the drawing it refers to.
    QtSvg ignores viewBox of <symbol>, so that cards are unreadable without this.
    """
    root = ET.parse(path).getroot()
    targets = {e.get("id"): e for e in root.iter() if e.get("id")}
    _replace_uses(root, targets)
    for defs in root.findall(f"{_SVG}defs"):
        root.remove(defs)
    return ET.tostring(root)


def _replace_uses(parent: ET.Element, targets: dict[str, ET.Element]):
    for index, element in enumerate(list(parent)):
        if element.tag == f"{_SVG}use":
            group = _group_from_use(element, targets[element.get(_HREF).removeprefix("#")])
            parent[index] = group
            _replace_uses(group, targets)
        elif element.tag != f"{_SVG}defs":
            _replace_uses(element, targets)


def _group_from_use(use: ET.Element, target: ET.Element) -> ET.Element:
    x, y = float(use.get("x", 0)), float(use.get("y", 0))
    if target.tag == f"{_SVG}symbol":
        left, top, box_width, box_height = map(float, target.get("viewBox").split())
        height = float(use.get("height"))
        scale = min(float(use.get("width")) / box_width, height / box_height)
        # All symbols of these cards are aligned with preserveAspectRatio="xMinYMid".
        y += (height - box_height * scale) / 2
        placement = f"translate({x},{y}) scale({scale}) translate({-left},{-top})"
        children = list(target)
    else:
        placement = f"translate({x},{y})"
        children = [target]

    group = ET.Element(f"{_SVG}g", {k: v for k, v in use.items() if k not in _USE_GEOMETRY})
    group.set("transform", f"{use.get('transform', '')} {placement}".strip())
    group.extend(deepcopy(child) for child in children)
    return group


class CardPixmaps:
    """This class provides pixmaps of cards. Each one is rendered once for a given size."""

    @staticmethod
    def code(card: Card) -> str:
        """Returns name of card file without extension. Example: QH"""
        return card.rank.abbreviation() + card.suit.abbreviation()

    @staticmethod
    @cache
    def get(code: str, width: int, height: int) -> QPixmap:
        pixmap = QPixmap(width, height)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        CardPixmaps._renderer(code).render(painter, QRectF(0, 0, width, height))
        painter.end()
        return pixmap

    @staticmethod
    @cache
    def _renderer(code: str) -> QSvgRenderer:
        path = Asset.path(f"cards/{code}.svg")
        if not path.exists():
            raise MyFileAccessException(path)
        return QSvgRenderer(QByteArray(flatten_svg(path)))
