# mecanumbot_fear_hri_behaviour

ROS 2 package that runs Fear HRI on Mecanumbot simulation or hardware.

## What it does

1. Subscribes to LaserScan (`scan` / `/mecanumbot/scan`).
2. Updates continuous `fear_level` (spike, rise, slow decay).
3. Selects with Double DQN: `freeze` / `avoid` / `catch_attention` / `task_middle|north|south`.
4. Runs brick-carry task + Nav2 Approach for avoid/retreat.
5. Logs fear and `policy=rl_dqn` each tick.

Weights: set `FEAR_DQN_MODEL` to `fear_mecanumbot/models/hri_dqn.npz`.

## Run with the Fear sim scene

```bash
export FEAR_DQN_MODEL=/path/to/fear_mecanumbot/models/hri_dqn.npz
export FEAR_USE_SIM=1
export FEAR_CATCH_ATTENTION=0

# terminal 1 — MuJoCo brick-carry
ros2 launch mecanumbot_bringup sim.launch.py \
  backend:=mujoco mode:=truth_twin scenario:=fear_hri_brick_carry \
  show_viewer:=true use_rviz:=false

# terminal 2 — Nav2 Approach shim in sim
ros2 run mecanumbot_sim mecanumbot_sim_nav_shim_node --ros-args \
  -p use_sim_time:=true \
  -p odom_topic:=/mecanumbot/odom \
  -p goal_topic:=/goal_pose \
  -p cmd_vel_topic:=/cmd_vel \
  -p amcl_pose_topic:=/amcl_pose \
  -p navigate_to_pose_action:=navigate_to_pose \
  -p navigate_through_poses_action:=navigate_through_poses

# terminal 3 — Fear HRI tree
ros2 launch mecanumbot_fear_hri_behaviour launch_fear_hri.launch.py
```

Expect: `Fear action policy: dqn`, `policy=rl_dqn`, later `ALL BRICKS DONE`.

## Build

```bash
colcon build --packages-select mecanumbot_fear_hri_behaviour
source install/setup.bash
```

Branch: `fahrad/fear_hri_behaviour` on `mecanumbot_behaviours`.  
Same package lives in this repository under `ros_draft/`.
