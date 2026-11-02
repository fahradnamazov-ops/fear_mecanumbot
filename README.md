# Fear HRI for Mecanumbot

Fahrad Namazov · MicroLab, Eötvös Loránd University  
https://github.com/fahradnamazov-ops/fear_mecanumbot

The robot carries bricks while a person moves nearby. A continuous `fear_level` (0–100) rises with LIDAR range and closing speed, spikes at 0.25 m or closer, and decays slowly. After the person is far again, fear-modulated speed stays about 0.47 below a proximity-only controller.

A Double DQN (numpy MLP) chooses `freeze`, `avoid`, `catch_attention`, or a lane: `task_middle`, `task_north`, `task_south`. Lane cost is travel time plus a blockage cost from the person’s current position. The robot does not predict when the person will leave, and it does not run a fixed wait timer. `catch_attention` is used on the real robot and masked in simulation.

The setup follows the internal-variable idea in Maroto-Gómez, Malfaz, Castro-González, Álvarez Arias, and Salichs, IEEE Access, 2024. This project uses one variable, fear, on the MicroLab Mecanumbot.

## Results (6 October 2026)

| Check | Result |
| --- | --- |
| Tests | 58 passed |
| Offline Double DQN | delivery 1.00, near collisions 0.00, about 12.2 steps |
| Live MuJoCo | 4/4 bricks, `policy=rl_dqn` |

Log: [evidence/EVIDENCE.txt](evidence/EVIDENCE.txt). Numbers: [models/hri_dqn_eval.json](models/hri_dqn_eval.json). Clip: `video/FearHRI_DoubleDQN_demo_for_professor.mp4`. Method: [docs/TECHNICAL_REPORT.md](docs/TECHNICAL_REPORT.md).

## Important: laptop vs live MuJoCo

| What you want | What to run |
| --- | --- |
| Fear / residual / DQN checks on a laptop | Offline steps below |
| The MuJoCo window with the robot carrying bricks | Live simulation (needs ROS 2 Humble + Mecanumbot stack) |

The README offline scripts are **not** the live MuJoCo viewer. If `scripts/validate_dqn.py` is missing, the clone is too old — pull the latest `main` first.

## 1. Offline (any laptop)

Python 3.10+.

```bash
cd fear_mecanumbot
git pull
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m pytest -q
python scripts/validate_dqn.py
python scripts/validate_route_cost.py
python scripts/residual_fear_demo.py
python scripts/v1_final_demo.py
```

You should see `models/hri_dqn.npz` in the tree. Residual gap after the person leaves should be about 0.47.

If `pytest` fails with a `launch_testing` / `pytest11` plugin error, run tests only from this package:

```bash
python -m pytest -q tests
```

Do not leave a ROS workspace `PYTHONPATH` active while running these offline scripts.

## 2. Live MuJoCo (lab machine / ROS 2 Humble)

Needs:

- ROS 2 Humble
- `mecanumbot_ws` with `mecanumbot_bringup`, `mecanumbot_sim`, and `mecanumbot_fear_hri_behaviour`
- weights at `models/hri_dqn.npz`
- display for the MuJoCo window

Point the weights at your clone, then start the brick-carry scene + Fear BT:

```bash
export FEAR_DQN_MODEL="$HOME/Documents/mecanumbot_directories/fear_mecanumbot/models/hri_dqn.npz"
export FEAR_USE_SIM=1
export FEAR_CATCH_ATTENTION=0
export FEAR_VIEWER_OVERVIEW=1
```

Terminal 1 — sim:

```bash
source /opt/ros/humble/setup.bash
source ~/mecanumbot_ws/install/setup.bash
ros2 launch mecanumbot_bringup sim.launch.py \
  backend:=mujoco mode:=truth_twin scenario:=fear_hri_brick_carry \
  show_viewer:=true use_rviz:=false
```

Terminal 2 — nav shim (Approach / retreat in sim):

```bash
source /opt/ros/humble/setup.bash
source ~/mecanumbot_ws/install/setup.bash
ros2 run mecanumbot_sim mecanumbot_sim_nav_shim_node --ros-args \
  -p use_sim_time:=true \
  -p odom_topic:=/mecanumbot/odom \
  -p goal_topic:=/goal_pose \
  -p cmd_vel_topic:=/cmd_vel \
  -p amcl_pose_topic:=/amcl_pose \
  -p navigate_to_pose_action:=navigate_to_pose \
  -p navigate_through_poses_action:=navigate_through_poses
```

Terminal 3 — Fear HRI tree:

```bash
source /opt/ros/humble/setup.bash
source ~/mecanumbot_ws/install/setup.bash
export FEAR_DQN_MODEL="$HOME/Documents/mecanumbot_directories/fear_mecanumbot/models/hri_dqn.npz"
export FEAR_USE_SIM=1
export FEAR_CATCH_ATTENTION=0
export PYTHONPATH="$HOME/Documents/mecanumbot_directories/fear_mecanumbot:${PYTHONPATH}"
ros2 launch mecanumbot_fear_hri_behaviour launch_fear_hri.launch.py
```

Success logs:

- `Fear action policy: dqn` or `policy=rl_dqn`
- `ALL BRICKS DONE` / `delivered=4/4`

Behaviour package sources: `ros_draft/mecanumbot_fear_hri_behaviour/` in this repo, or branch `fahrad/fear_hri_behaviour` on [hubaycsenge/mecanumbot_behaviours](https://github.com/hubaycsenge/mecanumbot_behaviours). Scenario: `fear_hri_brick_carry` in [Fortuz/mecanumbot_remote](https://github.com/Fortuz/mecanumbot_remote).

On my WSL setup the one-shot launcher is `bash scripts/wsl_e2e_dqn.sh` (paths are machine-specific). More detail: [docs/INTEGRATION.md](docs/INTEGRATION.md), [docs/HOW_TO_RUN.txt](docs/HOW_TO_RUN.txt).

## Where the pieces live

| Path | Contents |
| --- | --- |
| `fear_mecanumbot/` | Fear dynamics, environment, Double DQN |
| `ros_draft/` | ROS 2 behaviour package used in the October run |
| `sim_draft/` | `fear_hri_brick_carry` scenario and the MuJoCo files from that run |
| `models/` | `hri_dqn.npz` |
| `video/` | Demo clip for the live session |

## Licence

MicroLab Mecanumbot project. Apache-2.0 on the ROS package (`ros_draft/`).
