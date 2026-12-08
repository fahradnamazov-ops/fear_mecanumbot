#!/usr/bin/env python3
"""Publish fixed brick poses on /sim/props for real-robot PoC.

Brick carry on the Jetson listens to /sim/props (sim cubes). This node:
  - places 4 cubes at fixed map poses (default = sim start mat layout)
  - attaches a cube to the robot while the gripper is closed and nearby
  - drops it on the goal mat when the gripper opens near the goal

Run on the Jetson (second SSH), same ROS_DOMAIN_ID as the robot:

  source /opt/ros/humble/setup.bash
  source ~/mecanumbot_ws/install/setup.bash
  python3 ~/fear_mecanumbot/scripts/irl_fixed_bricks_publisher.py

Optional env (map frame, metres):
  FEAR_START_XY=-1.35,-0.20
  FEAR_GOAL_XY=1.35,-0.20
  FEAR_BRICK_XY=-1.35:0.10;-1.35:-0.10;-1.35:-0.30;-1.35:-0.50
"""

from __future__ import annotations

import math
import os

import rclpy
from geometry_msgs.msg import Pose, PoseStamped
from mecanumbot_msgs.msg import AccessMotorCmd, SimActor, SimActorArray
from nav_msgs.msg import Odometry
from rclpy.node import Node
from rclpy.qos import HistoryPolicy, QoSProfile, ReliabilityPolicy
from std_msgs.msg import String


def _xy(env: str, default: tuple[float, float]) -> tuple[float, float]:
    raw = os.environ.get(env, "").strip()
    if not raw:
        return default
    a, b = raw.split(",")
    return float(a), float(b)


def _bricks(default: list[tuple[str, float, float]]) -> list[tuple[str, float, float]]:
    raw = os.environ.get("FEAR_BRICK_XY", "").strip()
    if not raw:
        return default
    out = []
    for i, part in enumerate(raw.split(";")):
        x_s, y_s = part.split(":")
        out.append((f"brick_{i}", float(x_s), float(y_s)))
    return out


class FixedBricksPublisher(Node):
    def __init__(self) -> None:
        super().__init__("irl_fixed_bricks_publisher")
        self.start = _xy("FEAR_START_XY", (-1.35, -0.20))
        self.goal = _xy("FEAR_GOAL_XY", (1.35, -0.20))
        self.bricks = {
            name: [x, y]
            for name, x, y in _bricks(
                [
                    ("brick_0", -1.35, 0.10),
                    ("brick_1", -1.35, -0.10),
                    ("brick_2", -1.35, -0.30),
                    ("brick_3", -1.35, -0.50),
                ]
            )
        }
        self.delivered: set[str] = set()
        self.carried: str | None = None
        self.robot_xy = list(self.start)
        self.robot_yaw = 0.0
        self.grip_open = True
        self._goal_slots = [
            (self.goal[0] - 0.12, self.goal[1] + 0.12),
            (self.goal[0] + 0.12, self.goal[1] + 0.12),
            (self.goal[0] - 0.12, self.goal[1] - 0.12),
            (self.goal[0] + 0.12, self.goal[1] - 0.12),
        ]

        qos = QoSProfile(
            reliability=ReliabilityPolicy.BEST_EFFORT,
            history=HistoryPolicy.KEEP_LAST,
            depth=5,
        )
        self.pub = self.create_publisher(SimActorArray, "/sim/props", 10)
        self.create_subscription(Odometry, "/mecanumbot/odom", self._on_odom, qos)
        self.create_subscription(Odometry, "/odom", self._on_odom, qos)
        self.create_subscription(PoseStamped, "/amcl_pose", self._on_pose, qos)
        self.create_subscription(PoseStamped, "/sim/robot_pose", self._on_pose, qos)
        self.create_subscription(AccessMotorCmd, "/cmd_accessory_pos", self._on_grip, 10)
        self.create_subscription(String, "/fear/aruco_xy", self._on_aruco, 10)
        self.create_timer(0.1, self._tick)
        self.get_logger().info(
            "IRL fixed bricks: start=%s goal=%s n=%d"
            % (self.start, self.goal, len(self.bricks))
        )

    def _on_odom(self, msg: Odometry) -> None:
        if getattr(self, "_map_pose", False):
            return
        self.robot_xy = [
            float(msg.pose.pose.position.x),
            float(msg.pose.pose.position.y),
        ]
        q = msg.pose.pose.orientation
        self.robot_yaw = math.atan2(
            2.0 * (q.w * q.z + q.x * q.y),
            1.0 - 2.0 * (q.y * q.y + q.z * q.z),
        )

    def _on_pose(self, msg: PoseStamped) -> None:
        self._map_pose = True
        self.robot_xy = [float(msg.pose.position.x), float(msg.pose.position.y)]
        q = msg.pose.orientation
        self.robot_yaw = math.atan2(
            2.0 * (q.w * q.z + q.x * q.y),
            1.0 - 2.0 * (q.y * q.y + q.z * q.z),
        )

    def _on_aruco(self, msg: String) -> None:
        # "goal x y" or "brick_0 x y" from the ArUco camera node, metres in map.
        parts = msg.data.split()
        if len(parts) != 3:
            return
        name, x_s, y_s = parts
        try:
            x, y = float(x_s), float(y_s)
        except ValueError:
            return
        if name == "start":
            self.start = (x, y)
            self.get_logger().info("aruco start -> (%.2f, %.2f)" % (x, y))
            return
        if name == "goal":
            self.goal = (x, y)
            self._goal_slots = [
                (x - 0.12, y + 0.12),
                (x + 0.12, y + 0.12),
                (x - 0.12, y - 0.12),
                (x + 0.12, y - 0.12),
            ]
            self.get_logger().info("aruco goal -> (%.2f, %.2f)" % (x, y))
            return
        if name in self.bricks and name != self.carried and name not in self.delivered:
            self.bricks[name] = [x, y]
            self.get_logger().info("aruco %s -> (%.2f, %.2f)" % (name, x, y))

    def _on_grip(self, msg: AccessMotorCmd) -> None:
        # Open grip uses larger gl / smaller gr in brick_carry GRIP_OPEN
        self.grip_open = float(msg.gl_pos) >= 5.0

    def _nearest_free(self) -> str | None:
        rx, ry = self.robot_xy
        best = None
        best_d = 1e9
        for name, (x, y) in self.bricks.items():
            if name in self.delivered or name == self.carried:
                continue
            d = math.hypot(x - rx, y - ry)
            if d < best_d:
                best_d = d
                best = name
        return best if best_d < 0.45 else None

    def _attach_point(self) -> tuple[float, float]:
        # Slightly in front of the robot
        reach = 0.18
        return (
            self.robot_xy[0] + reach * math.cos(self.robot_yaw),
            self.robot_xy[1] + reach * math.sin(self.robot_yaw),
        )

    def _tick(self) -> None:
        rx, ry = self.robot_xy
        near_goal = math.hypot(self.goal[0] - rx, self.goal[1] - ry) < 0.45 and rx >= (
            self.goal[0] - 0.35
        )

        if self.carried is None and not self.grip_open:
            name = self._nearest_free()
            if name is not None:
                self.carried = name
                self.get_logger().info("attach %s" % name)

        if self.carried is not None:
            if self.grip_open and near_goal:
                slot = self._goal_slots[len(self.delivered) % 4]
                self.bricks[self.carried] = [slot[0], slot[1]]
                self.delivered.add(self.carried)
                self.get_logger().info(
                    "drop %s at goal (%d/4)" % (self.carried, len(self.delivered))
                )
                self.carried = None
            else:
                ax, ay = self._attach_point()
                self.bricks[self.carried] = [ax, ay]

        msg = SimActorArray()
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.header.frame_id = "map"
        msg.scenario_name = "irl_fixed_bricks"
        for i, (name, (x, y)) in enumerate(self.bricks.items()):
            actor = SimActor()
            actor.id = i
            actor.name = name
            actor.kind = "cube"
            actor.is_subject = False
            actor.visible_to_lidar = True
            actor.pose = Pose()
            actor.pose.position.x = float(x)
            actor.pose.position.y = float(y)
            actor.pose.position.z = 0.035
            actor.pose.orientation.w = 1.0
            msg.actors.append(actor)
        self.pub.publish(msg)


def main() -> None:
    rclpy.init()
    node = FixedBricksPublisher()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    node.destroy_node()
    rclpy.shutdown()


if __name__ == "__main__":
    main()
