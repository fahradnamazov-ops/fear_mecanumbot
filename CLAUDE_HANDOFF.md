# Mecanumbot Fear HRI — handoff for Claude

Fahrad Namazov, MicroLab, ELTE. Supervisor: Csenge Hubay. Date of this note: 8 Dec 2026.

Two projects exist. Do not edit the finished one.

- Finished, do not change unless asked: Custom-Criteria Path Planning (Nav2). Written record: `C:\Users\Fahrad\Desktop\Embodied_intelligence\Custom_Criteria_Path_Planning_Mecanumbot.md`. Repo: https://github.com/mihalyilevente/mecanumbot-path-planner
- Active project: Fear HRI on the real Mecanumbot, Double DQN, brick carry. Code: `C:\Users\Fahrad\Desktop\AI Lab\fear_mecanumbot`

## Robot

- Jetson Orin Nano, user `ubuntu`, address `192.168.0.240`
- Laptop on the APOLLO Wi-Fi. That network must be Private, and the Windows firewall must be off, or the laptop cannot see ROS topics.
- ROS 2 Humble, Cyclone DDS, `ROS_DOMAIN_ID=19`, `RMW_IMPLEMENTATION=rmw_cyclonedds_cpp`
- Workspace on the robot: `~/mecanumbot_ws`
- Fear scripts on the robot: `~/fear_mecanumbot`
- Boot service `ros2.service` starts the base, the map, and Nav2. Do not start the path-planner Nav2 (`start_nav2.sh`) for Fear.
- Map the team wants: **AI_dept**, 279×325, resolution 0.07, origin (-10.4, -13.2). File on the robot: `/home/ubuntu/mecanumbot_ws/install/mecanumbot_description/share/mecanumbot_description/maps/AI_dept/AI_dept.yaml`
- On this Wi-Fi the robot boots **Etho_test**, not AI_dept. Load AI_dept for the session with `ros2 service call /map_server/load_map nav2_msgs/srv/LoadMap`. Do not restart `ros2.service` after that load, or Etho_test comes back.
- After the last power-on the Jetson clock was 1 Jan 1970. Timestamps in ROS were a few hundred seconds. That clock needs to be set before the next run.
- RViz on the Jetson has no display. Use WSL on the laptop. Light config that does not freeze: `C:\Users\Fahrad\Desktop\AI Lab\fear_pose.rviz` with `LIBGL_ALWAYS_SOFTWARE=1`. Do not open `model.rviz`. It freezes WSL (shader error plus too many displays).
- WSL must `source ~/mecanumbot_ws/install/setup.bash` or the robot meshes are missing. Cyclone file: `~/cyclonedds_robot.xml`.
- `/amcl_pose` has two types at once (`PoseStamped` and `PoseWithCovarianceStamped`). Read it with an explicit type. The pose bridge is `~/fear_mecanumbot/scripts/amcl_to_sim_pose.py`. It copies `/amcl_pose` onto `/sim/robot_pose`. It does not move the robot.
- Last accepted pose on AI_dept: about **(0.93, -1.02)**.

## What the real run did wrong (8 Dec 2026)

The robot moved, then drove badly.

1. **It does not avoid walls, and it did not freeze on contact.** Freeze was written for a person pose, not for lidar hits. If no person pose has been seen, person range is forced to at least 2 m, so a wall at a few centimetres still looks far. The DQN then keeps the task action. `brick_carry.py` drives straight to a coordinate. Its only obstacle boxes are the simulator arena, not AI_dept.
2. **It cannot find the bricks.** The run used guessed map coordinates near (1.20, -0.70). The camera reader was never started on the Jetson. The ArUco updates exist only on the laptop copy.
3. **Fear of a person did not show.** A person who is only a shape in the lidar is not a person pose, so the same 2 m floor applies.

A laptop-side fix now stops the robot when the front lidar (90 degrees either side of forward) is within **0.40 m**. Log line: `obstacle freeze: lidar=...`. That change is **not installed on the Jetson**. It still does not steer around furniture.

## ArUco already placed in the lab

Department sheet: `C:\Users\Fahrad\Downloads\aruco_4x4_30mm_6x6_250.pdf`
Dictionary **DICT_6X6_250**. Black square **30 mm**. Print at 100 percent.

| Id | Role | Where it is |
|---|---|---|
| 0 | start | on the cupboard door, above the bricks. The head can look up. |
| 1 | goal / drop | low sticker on the other cabinet. Do not add a second id 1. |
| 6, 7, 8, 9 | four bricks | wooden cubes in a row on the floor, left to right. Marker faces the robot. |

The reader is `fear_mecanumbot/scripts/aruco_bricks.py`. It publishes `std_msgs/String` on `/fear/aruco_xy` as `start x y`, `goal x y`, or `brick_0 x y`. The brick publisher and `brick_carry.py` were updated on the laptop to apply those messages. Default marker size is 0.03 m.

## Simulation

`fear_hri_brick_carry.yaml` is a small arena, not AI_dept. There is no launch flag that puts Fear on AI_dept. The installed launcher rejects `condition:=none`. A local sim that does run is:

`ros2 launch mecanumbot_bringup sim.launch.py mode:=truth_twin scenario:=fear_hri_brick_carry`

with `FEAR_USE_SIM=1` and `FEAR_CATCH_ATTENTION=0`. That scene is not the department map.

## Files that matter

- Behaviour: `fear_mecanumbot/ros_draft/mecanumbot_fear_hri_behaviour/`
- DQN weights expected on the robot: `~/fear_mecanumbot/models/hri_dqn.npz`
- Real-robot brick poses: `fear_mecanumbot/scripts/irl_fixed_bricks_publisher.py`
- Pose bridge: `fear_mecanumbot/scripts/amcl_to_sim_pose.py` (created on the Jetson during the lab session)
- Camera topic used by the reader: `/camera/image_raw/compressed`
- Camera frame: `mecanumbot/camera_rgb_optical_frame`

Do not apt-install display or OpenCV packages on the Jetson unless a check shows `cv2.aruco` is missing. Do not unplug the OpenCR USB cable. Do not launch the robot base from WSL.
