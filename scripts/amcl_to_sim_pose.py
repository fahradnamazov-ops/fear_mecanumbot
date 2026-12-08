#!/usr/bin/env python3
"""Copy AMCL's map pose onto /sim/robot_pose for the real-robot Fear task.

The brick task listens for geometry_msgs/PoseStamped on /sim/robot_pose.
AMCL publishes geometry_msgs/PoseWithCovarianceStamped on /amcl_pose.
"""

import rclpy
from geometry_msgs.msg import PoseStamped, PoseWithCovarianceStamped
from rclpy.node import Node


class Bridge(Node):
    def __init__(self) -> None:
        super().__init__("amcl_to_sim_pose")
        self.pub = self.create_publisher(PoseStamped, "/sim/robot_pose", 10)
        self.create_subscription(
            PoseWithCovarianceStamped, "/amcl_pose", self.on_pose, 10
        )
        self.get_logger().info("map pose is now on /sim/robot_pose")

    def on_pose(self, msg: PoseWithCovarianceStamped) -> None:
        out = PoseStamped()
        out.header = msg.header
        out.pose = msg.pose.pose
        self.pub.publish(out)


def main() -> None:
    rclpy.init()
    node = Bridge()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    node.destroy_node()
    rclpy.shutdown()


if __name__ == "__main__":
    main()
