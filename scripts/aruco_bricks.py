#!/usr/bin/env python3
"""Read ArUco markers and publish their map positions for the brick task.

Use the department sheet aruco_4x4_30mm_6x6_250.pdf. Dictionary DICT_6X6_250,
black square 30 mm. Id 0 is the start mat. Id 1 is the goal mat. Ids 6, 7, 8
and 9 are the four bricks. The cabinet already carries a copy of id 1, so
cover that sticker or the goal will jump between the cabinet and the mat.

The printed black square must be 6 cm on a side. The rough map coordinates
still come from FEAR_BRICK_XY. This node overwrites a brick only while its
marker is in the camera image.

  python3 ~/fear_mecanumbot/scripts/aruco_bricks.py
"""

from __future__ import annotations

import os

import rclpy
from cv_bridge import CvBridge
from geometry_msgs.msg import PointStamped
from rclpy.node import Node
from rclpy.qos import HistoryPolicy, QoSProfile, ReliabilityPolicy
from sensor_msgs.msg import CompressedImage, Image
from std_msgs.msg import String
from tf2_ros import Buffer, TransformListener
import tf2_geometry_msgs  # noqa: F401  registers PointStamped transform

try:
    import cv2
except ImportError as exc:  # pragma: no cover
    raise SystemExit("OpenCV with the aruco module is required") from exc


# Department sheet: DICT_6X6_250, 30 mm. Id 1 is already stuck on the cabinet.
MARKER_NAMES = {
    ("6X6_250", 0): "start",
    ("6X6_250", 1): "goal",
    ("6X6_250", 6): "brick_0",
    ("6X6_250", 7): "brick_1",
    ("6X6_250", 8): "brick_2",
    ("6X6_250", 9): "brick_3",
}
MARKER_M = float(os.environ.get("FEAR_ARUCO_SIZE_M", "0.03"))


def _camera_matrix(width: int, height: int):
    # Used when no calibration file is present. Good enough to walk up to a
    # 6 cm marker; a measured calibration makes the last centimetres tighter.
    fx = float(os.environ.get("FEAR_CAM_FX", str(0.9 * width)))
    fy = float(os.environ.get("FEAR_CAM_FY", str(fx)))
    cx = float(os.environ.get("FEAR_CAM_CX", str(width / 2.0)))
    cy = float(os.environ.get("FEAR_CAM_CY", str(height / 2.0)))
    import numpy as np

    matrix = np.array([[fx, 0.0, cx], [0.0, fy, cy], [0.0, 0.0, 1.0]], dtype=np.float64)
    dist = np.zeros((5, 1), dtype=np.float64)
    return matrix, dist


def _detect(gray):
    found = []
    dictionaries = (("6X6_250", cv2.aruco.DICT_6X6_250),)
    for name, code in dictionaries:
        dictionary = cv2.aruco.getPredefinedDictionary(code)
        if hasattr(cv2.aruco, "ArucoDetector"):
            detector = cv2.aruco.ArucoDetector(dictionary, cv2.aruco.DetectorParameters())
            corners, ids, _rejected = detector.detectMarkers(gray)
        else:
            dictionary = cv2.aruco.Dictionary_get(code)
            params = cv2.aruco.DetectorParameters_create()
            corners, ids, _rejected = cv2.aruco.detectMarkers(
                gray, dictionary, parameters=params
            )
        if ids is None:
            continue
        for marker_corners, marker_id in zip(corners, ids.flatten().tolist()):
            found.append((name, int(marker_id), marker_corners))
    return found


def _marker_translation(corners, marker_m, matrix, dist):
    import numpy as np

    half = marker_m / 2.0
    obj = np.array(
        [
            [-half, half, 0.0],
            [half, half, 0.0],
            [half, -half, 0.0],
            [-half, -half, 0.0],
        ],
        dtype=np.float32,
    )
    image_pts = corners.reshape(4, 2).astype(np.float32)
    flag = getattr(cv2, "SOLVEPNP_IPPE_SQUARE", cv2.SOLVEPNP_ITERATIVE)
    ok, _rvec, tvec = cv2.solvePnP(
        obj,
        image_pts,
        matrix,
        dist,
        flags=flag,
    )
    if not ok:
        return None
    return tvec.reshape(3)


class ArucoBricks(Node):
    def __init__(self) -> None:
        super().__init__("aruco_bricks")
        self.bridge = CvBridge()
        self.pub = self.create_publisher(String, "/fear/aruco_xy", 10)
        self.tf_buffer = Buffer()
        self.tf_listener = TransformListener(self.tf_buffer, self)
        self.camera_frame = os.environ.get(
            "FEAR_CAMERA_FRAME", "mecanumbot/camera_rgb_optical_frame"
        )
        self._last = {}
        topic = os.environ.get("FEAR_IMAGE_TOPIC", "/camera/image_raw/compressed")
        qos = QoSProfile(
            reliability=ReliabilityPolicy.BEST_EFFORT,
            history=HistoryPolicy.KEEP_LAST,
            depth=1,
        )
        if topic.endswith("/compressed"):
            self.create_subscription(CompressedImage, topic, self._on_compressed, qos)
        else:
            self.create_subscription(Image, topic, self._on_raw, qos)
        self.get_logger().info(
            "ArUco watching %s frame %s marker %.0f mm"
            % (topic, self.camera_frame, MARKER_M * 1000.0)
        )

    def _on_compressed(self, msg: CompressedImage) -> None:
        import numpy as np

        raw = np.frombuffer(msg.data, dtype=np.uint8)
        frame = cv2.imdecode(raw, cv2.IMREAD_COLOR)
        if frame is None:
            return
        self._handle(frame, msg.header.stamp)

    def _on_raw(self, msg: Image) -> None:
        frame = self.bridge.imgmsg_to_cv2(msg, desired_encoding="bgr8")
        self._handle(frame, msg.header.stamp)

    def _handle(self, frame, stamp) -> None:
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        found = _detect(gray)
        if not found:
            return
        matrix, dist = _camera_matrix(gray.shape[1], gray.shape[0])
        for dictionary_name, marker_id, marker_corners in found:
            name = MARKER_NAMES.get((dictionary_name, int(marker_id)))
            if name is None:
                continue
            tvec = _marker_translation(marker_corners, MARKER_M, matrix, dist)
            if tvec is None:
                continue
            mapped = self._to_map(tvec, stamp)
            if mapped is None:
                continue
            x, y = mapped
            previous = self._last.get(name)
            if previous is not None and abs(previous[0] - x) < 0.02 and abs(previous[1] - y) < 0.02:
                continue
            self._last[name] = (x, y)
            out = String()
            out.data = "%s %.3f %.3f" % (name, x, y)
            self.pub.publish(out)
            self.get_logger().info("saw %s at (%.2f, %.2f)" % (name, x, y))

    def _to_map(self, tvec, stamp):
        point = PointStamped()
        point.header.stamp = stamp
        point.header.frame_id = self.camera_frame
        point.point.x = float(tvec[0])
        point.point.y = float(tvec[1])
        point.point.z = float(tvec[2])
        try:
            transformed = self.tf_buffer.transform(point, "map", timeout=rclpy.duration.Duration(seconds=0.2))
        except Exception as exc:
            self.get_logger().warn("camera is not in the map yet: %s" % exc, throttle_duration_sec=2.0)
            return None
        return float(transformed.point.x), float(transformed.point.y)


def main() -> None:
    rclpy.init()
    node = ArucoBricks()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    node.destroy_node()
    rclpy.shutdown()


if __name__ == "__main__":
    main()
