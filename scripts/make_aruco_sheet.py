#!/usr/bin/env python3
"""Write a printable A4 sheet of the Fear ArUco markers.

The black square is 6 cm when the page is printed at 100 percent scale.
"""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

OUT = Path(__file__).resolve().parents[1] / "markers" / "aruco_sheet.png"
DPI = 300
MARKER_MM = 60
LABELS = (
    (0, "GOAL MAT"),
    (1, "BRICK 0"),
    (2, "BRICK 1"),
    (3, "BRICK 2"),
    (4, "BRICK 3"),
)


def main() -> None:
    page_w = int(210 / 25.4 * DPI)
    page_h = int(297 / 25.4 * DPI)
    marker_px = int(MARKER_MM / 25.4 * DPI)
    page = np.full((page_h, page_w), 255, dtype=np.uint8)
    dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    cv2.putText(
        page,
        "Fear ArUco  -  print at 100%  -  black square is 6 cm",
        (80, 120),
        cv2.FONT_HERSHEY_SIMPLEX,
        1.1,
        0,
        2,
        cv2.LINE_AA,
    )
    origin_x = 160
    origin_y = 220
    col_w = (page_w - 2 * origin_x) // 2
    row_h = 980
    for index, (marker_id, label) in enumerate(LABELS):
        col = index % 2
        row = index // 2
        x = origin_x + col * col_w
        y = origin_y + row * row_h
        marker = cv2.aruco.generateImageMarker(dictionary, marker_id, marker_px)
        page[y : y + marker_px, x : x + marker_px] = marker
        cv2.putText(
            page,
            "%s   id %d" % (label, marker_id),
            (x, y + marker_px + 70),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.2,
            0,
            2,
            cv2.LINE_AA,
        )
    OUT.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(OUT), page)
    print(OUT)


if __name__ == "__main__":
    main()
