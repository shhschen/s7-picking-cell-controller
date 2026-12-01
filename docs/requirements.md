# Requirements

> **What this page is.** The cell controller was built against a given set of requirements. This page states them in one place, because the other documents refer to them by number: **FR-01 to FR-09** are the functional requirements, **AT-01 to AT-08** the acceptance tests, and **EX-01** is one extra test this repository adds. Where the build differs from a requirement, the column "In this build" says so; [`architecture.md`](architecture.md) section 16 explains the scope reduction of 2026-11-27. **Nothing has been run yet** (S7-PLCSIM is not installed), so every "built" below means written and compiled, not tested.

## 1. Purpose

An S7-1500 acts as the **cell controller** of a goods-to-person robotic picking station. It coordinates totes, a vision system and a robot, and it recovers on its own from the ways picking fails. The vision system and the robot are simulated.

In robotic piece picking, a **source tote** holding many items of one product is presented to a robot, which picks a given number of items into an **order tote**. Software decides where to pick: the vision system finds grasp points and scores them. The PLC decides when: it brings the totes in and out, asks the vision system for a pick, tells the robot to execute it, checks the result and handles every failure.

Picking fails often and in many ways: no good grasp, an item dropped, two items picked at once, a tote that is empty earlier than the warehouse control system (WCS) thought. The real throughput of the cell depends on how fast it recovers, not only on how fast it picks.

## 2. The cell

```
  Source tote conveyor               Order tote conveyor
  [in]-->[ Source position ]-->[out]   [in]-->[ Order position ]-->[out]
                 |                                   ^
            camera above                             |
                 |            +-------------+        |
                 +----------> |    Robot    | -------+
                              | (black box) |
                              +-------------+
  Order-tote scale under the order position (weight check)
  Light curtain and a door switch around the cell
```

| Part | Detail |
|---|---|
| Source position | A stop, a clamp (the *clamp* output and the *clamped* sensor) and a tote-present photo-eye |
| Order position | The same, plus a **scale** under it: an analog input in grams |
| Robot | A black box with a handshake over PROFINET I/O (section 4). **No robot motion is programmed in the PLC**: the PLC says *what* to do, not *how* |
| Vision system | Finds pick candidates in the source tote and scores them (section 4) |
| Safety devices | A light curtain and a door switch (section 6) |

## 3. The plant simulation

| Simulated part | Behavior |
|---|---|
| Conveyors, clamps and scale (OB30) | A tote arrives 3 s after it is requested. The scale reads the weight in the order tote with ±2 g of noise |
| Robot | Follows the handshake. One pick cycle takes **2.5 s**. The outcome of each pick is random, with settable rates: success 92%, **missed grasp** 4%, **dropped item** 2%, **double pick** 2%. A double pick adds the weight of two items to the scale; a drop adds none |
| Vision system | Keeps a count of the items in the source tote. On request it answers after **150 to 600 ms** with up to three pick candidates, each `{x, y, z, rotation, score}`, or with **no candidate** when the tote is empty. At a settable rate it answers "no candidate" even when items remain |

The requirements allow the vision simulator to be an external program reached over TCP, or a block inside the PLC that exchanges the same telegrams through a data block. **This build uses the block inside the PLC** (`SimulateVision`, decided 2026-11-21; see [`architecture.md`](architecture.md) section 14, item 9). The robot simulator is a block called from OB30.

## 4. Interfaces

### PLC and vision system

Fixed-length ASCII telegrams of **48 characters**, field widths in [`interface_spec.md`](interface_spec.md). The PLC is the client.

| Telegram | Direction | Content |
|---|---|---|
| `REQ` | PLC to vision | Sequence number, source tote ID, product ID |
| `RES` | vision to PLC | Sequence number, candidate count (0 to 3), then the best candidate: x, y, z in mm, rotation in 0.1 degrees, score 0 to 100 |
| `LIF` | both directions, every 1 s | The heartbeat. 3 s without one means the link is down |

A `RES` whose sequence number does not match the outstanding `REQ` is discarded. **No `RES` within 1 s is a timeout.**

*In this build* `REQ` also carries a **rank** (1 to 3), and `RES` the rank it answers. Rank 1 asks for a fresh image; rank 2 or 3 asks for the next-best candidate of the image already taken. This is how FR-03 ("the next candidate") works with a `RES` that carries only the best one; see [`architecture.md`](architecture.md) section 14, item 1.

### PLC and robot

Handshake bits and a data block, as if over PROFINET I/O.

| PLC to robot | Robot to PLC |
|---|---|
| `Enable`, `Reset` | `Ready`, `Fault`, `FaultCode` |
| `PickRequest` with the target pose (x, y, z, rotation) | `PickAck` (the pose is received and the robot is moving) |
| `PlaceRequest` | `PickDone` with `GripperVacuumOK` |
| `Abort` | `PlaceDone`, `InHome` |

**Every request is held until it is acknowledged and is dropped when the acknowledgment arrives.** This is a four-way handshake: the PLC sets the request, the robot sets the acknowledgment, the PLC drops the request, the robot drops the acknowledgment. Every step has a timeout.

## 5. Functional requirements

| ID | Requirement | In this build |
|---|---|---|
| **FR-01** | **Order execution.** An order `{OrderId, ProductId, Quantity}` is taken from a queue in a data block. Request the source and the order tote, clamp both, then pick until the scale confirms the quantity | Built, but **one order at a time, no queue**: a second order waits for the first. Quantity 1 to 999 |
| **FR-02** | **Pick cycle.** Vision request, then the best candidate with a score of at least 60, then the robot picks, then the `GripperVacuumOK` check, then place, then the **weight check**: the scale must rise by the weight of one item, plus or minus 30% | Built |
| **FR-03** | **Missed grasp** (no vacuum): retry with the next candidate. After 3 misses in a row, request a fresh image | Built: the retry uses rank 2 and 3 of the same image, so "3 misses in a row" means the first attempt and two retries |
| **FR-04** | **Dropped item** (the vacuum is lost before the place, and the scale does not change): count it, request a fresh image, continue | Built |
| **FR-05** | **Double pick** (the scale rises by two items): count it as two if the order allows it. If it overshoots, flag the order tote for a manual check and send it to the outfeed with a reason | Built, but the flag is the manual-check lamp, with **no reason code** |
| **FR-06** | **No candidate:** ask again twice. If there is still none, declare the **source tote empty**, release it, report it to the WCS log and request the next source tote if the order is not complete | Built, but **no report to the WCS log** (dropped) |
| **FR-07** | **Link and robot faults.** A vision timeout or a link that is down pauses picking, keeps the totes clamped and resumes by itself when the link is back. A robot `Fault` raises an alarm with the `FaultCode`, sends `Abort`, waits for `Reset` and resumes | Built, but **no alarm**: the fault code, the pause reason and the counters show the event (the robot's code is `CellStatus.robotFaultCode`). A timeout with the link up is a retry, not a pause (`architecture.md` section 7) |
| **FR-08** | **Metrics.** Picks per hour, the **first-attempt success rate**, misses, drops, double picks, the **mean time to recover** per failure type, and the **availability** of the cell with the downtime split by reason (starved of totes, vision, robot, safety) | **Not built** (dropped). The counters of `ExecuteOrder` stand in for the counts |
| **FR-09** | **Modes.** **Auto**, **Step** (one pick cycle per operator command, for commissioning), **Manual** (conveyors and clamps) and **Stop** | Built |

## 6. Safety

**Baseline, on a standard CPU.** The light curtain and the door switch cause a **safe-stop request** to the robot (`Enable` is dropped) and stop the conveyors. A restart needs the guard closed **and** a reset command. The stop is recorded as safety downtime. The documentation states that a real cell implements this in a safety PLC or a safety relay with rated devices: the baseline only shows the sequence.

*In this build:* built as `GuardSafety` in ladder logic, as ordinary code in the standard program, reading ordinary inputs. The project's CPU is an F-CPU (CPU 1516F-3 PN/DP), but no F-program and no fail-safe I/O are written. The safety downtime is not recorded, because the metrics are not built.

**Stretch goal.** An F-CPU (CPU 1516F) with an F-program for the light curtain and the door switch, simulated in S7-PLCSIM. *Not built.* The project already uses the F-CPU, so that part is in place; the F-program and the fail-safe I/O are not written, and the blocks that TIA Portal generates for an F-CPU are left as they are.

## 7. Acceptance tests

| ID | Test | Passes when | In this build |
|---|---|---|---|
| **AT-01** | An order of 10 items at the default failure rates | The order completes with exactly 10 items by weight. Every failure is recovered without operator action | Planned |
| **AT-02** | Miss rate set to 100% for 5 picks | Retries with the next candidates, then a fresh image after 3 misses in a row, then normal picking once the rate is restored. The counters match the logs | Planned; the counters stand in for the logs. The cell asks for a fresh image after 3 misses in a row: the first attempt and two retries |
| **AT-03** | The source tote holds 6 items and the order wants 10 | The source tote is declared empty after 6 and the repeated request. The next source tote is requested and the order completes | Planned |
| **AT-04** | Vision replies are delayed by 2 s | The timeouts are counted. Picking pauses and resumes. No pick is sent with a stale candidate | Planned. With the link up a timeout is a retry, not a pause: the pause reason stays 0 (`architecture.md` section 7) |
| **AT-05** | The vision connection is closed for 10 s | Picking is paused within 3 s. The totes stay clamped. Picking resumes by itself | Planned |
| **AT-06** | A forced double pick on the last item | The overshoot is detected. The order tote is flagged and sent out with a reason | Planned; no reason code (FR-05) |
| **AT-07** | The light curtain is broken in the middle of a pick | The robot's enable is dropped in the same cycle. There is no restart until the guard is clear **and** a reset is given. The safety downtime is recorded | Planned; no downtime record |
| **AT-08** | A 30-minute run at the default rates | Picks per hour, the first-attempt success rate and the availability are reported and agree with the logs | **Dropped** (needs the metrics) |
| **EX-01** | `injectRobotFault` is set in the middle of a pick | The robot's fault code is shown, the abort and reset sequence runs, and picking resumes after the reset | An extra test of this repository: AT-01 to AT-08 do not test the robot-fault part of FR-07 |

How each test is provoked from a watch table is in [`architecture.md`](architecture.md) section 13.

## 8. Not part of the requirements, and not built

An operator screen (HMI) with the cell state, the last pick candidates and the metrics; an OPC UA server that exposes the metrics and the order status (it needs S7-PLCSIM Advanced); the F-CPU safety program of section 6.

## 9. Terms

| Term | Meaning |
|---|---|
| Tote | A container that moves on the conveyors |
| Source tote, order tote | The tote the items are picked from, and the one they are placed into |
| WCS | Warehouse control system: the software above the cell that releases the orders |
| Candidate | One possible grasp point found by the vision system, with a score |
| First-attempt success | A pick that succeeds on the first try, with no retry |
| Double pick | The robot picks up two items at once |
