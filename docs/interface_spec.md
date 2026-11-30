# Interface specification

> **Status: the Phase 2 design (reviewed 2026-11-21), with the differences of the build marked: the transport in section 8 is one slot per direction, and the logs and alarms of the design were dropped (architecture section 16). Both sides are built and compile; nothing has been run yet.** Defines the two external interfaces of the cell controller: the vision link (fixed-length telegrams) and the robot link (handshake bits and a data block). Read [`architecture.md`](architecture.md) first for where these fit; the `FR-nn` numbers are defined in [`requirements.md`](requirements.md). Both partners are **simulated inside the PLC** (`SimulateVision`, `SimulateRobot`), and the control logic is written against exactly what is specified here.

## 1. Scope and transport

| Interface | Partner | Carried by |
|---|---|---|
| **Vision link** | Vision system (simulated) | Fixed-length ASCII telegrams of **48 characters**: `REQ`, `RES`, `LIF` |
| **Robot link** | Robot (simulated black box) | Handshake bits and a pose in the DB `RobotIf`, as if over PROFINET I/O |

The PLC is the **client** of the vision link: it sends `REQ` (the request for a pick candidate), the vision system answers with `RES` (the response), and both send `LIF` (the heartbeat). The telegrams are carried through one slot per direction in the DB `VisionLink` (section 8). The telegram layer is separate from the transport, so the same layer could be carried over TCP with `TSEND_C` and `TRCV_C`; that is not planned.

## 2. Telegram conventions

- A telegram is **exactly 48 characters**, ASCII only, held in the PLC as `String[48]`. Positions below are 0-based.
- **Text fields** are left-justified and padded on the right with spaces.
- **Numeric fields** are right-justified and **zero-padded on the left**, with a fixed width. Signed fields carry a leading `+` or `-` that counts toward the width.
- **Unused trailing positions are spaces.** A receiver ignores them.
- In the examples, `·` stands for a space.

## 3. `REQ` — PLC to vision

Asks for a pick candidate.

| Positions | Width | Field | Format |
|---|---|---|---|
| 0–2 | 3 | Type | `REQ` |
| 3–7 | 5 | Sequence number | `00001` to `99999`, then wraps to `00001` |
| 8 | 1 | **Rank** | `1`, `2` or `3` |
| 9–18 | 10 | Source tote ID | Text |
| 19–30 | 12 | Product ID | Text |
| 31–47 | 17 | Filler | Spaces |

**Rank** says which candidate is wanted:

- **`1`: take a fresh image** and return the best candidate.
- **`2` or `3`: return the second or third best candidate of the image already taken** by the last rank-1 request, without taking a new one.

The PLC uses rank 2 and 3 for the retries after a missed grasp, and rank 1 for everything else (architecture section 7). This field is this draft's answer to the "next candidate" of FR-03 (`requirements.md`); see architecture section 14, question 1.

```
REQ000421SRC0000017PRD-A························
```

Sequence 42, rank 1, source tote `SRC0000017`, product `PRD-A`.

## 4. `RES` — vision to PLC

Answers a `REQ`.

| Positions | Width | Field | Format |
|---|---|---|---|
| 0–2 | 3 | Type | `RES` |
| 3–7 | 5 | Sequence number | The sequence number of the `REQ` it answers |
| 8 | 1 | Candidate count | `0` to `3`: how many candidates the image holds |
| 9 | 1 | Rank | The rank of the candidate returned (echo of the `REQ`) |
| 10–14 | 5 | x (mm) | `+nnnn` or `-nnnn` |
| 15–19 | 5 | y (mm) | `+nnnn` or `-nnnn` |
| 20–24 | 5 | z (mm) | `+nnnn` or `-nnnn` |
| 25–28 | 4 | Rotation | `0000` to `3599`, in 0.1° |
| 29–31 | 3 | Score | `000` to `100` |
| 32–47 | 16 | Filler | Spaces |

If the count is `0`, or the requested rank is above the count, there is no candidate for that request: the candidate fields are all zeros.

```
RES0004231+0123-0045+02100900087················
RES0004301+0000+0000+00000000000················
```

The first: sequence 42, three candidates, rank 1, x = +123 mm, y = −45 mm, z = +210 mm, rotation 90.0°, score 87. The second: sequence 43, no candidate.

## 5. `LIF` — both directions, every 1 s

A heartbeat.

| Positions | Width | Field | Format |
|---|---|---|---|
| 0–2 | 3 | Type | `LIF` |
| 3–7 | 5 | Counter | The sender's own counter, `00001` to `99999`, wrapping |
| 8–47 | 40 | Filler | Spaces |

```
LIF00007········································
```

The example is `LIF00007` followed by 40 spaces. The PLC does not compare the counter with the one before; it checks only that the five counter characters are digits (the vision simulator ignores the PLC's `LIF`). A `LIF` whose counter is not a number counts as a malformed telegram, not as a heartbeat.

## 6. Rules and timing on the PLC side

| Rule | Detail |
|---|---|
| **Validation** | A telegram is discarded if the type is unknown, a numeric field holds a non-digit, or a sign is missing. It is counted (`malformedTelegrams`); the last telegram taken in stays in `lastReceived`. The telegram log of the design is dropped |
| **One request at a time** | The PLC sends the next `REQ` only after the outstanding one is answered or timed out |
| **Sequence check** | A `RES` is accepted only if its sequence number matches the outstanding `REQ` **and** its rank equals the requested rank. Anything else is discarded and counted (`staleTelegrams`). **A `RES` that arrives after its `REQ` timed out can therefore never reach a pick**: the next `REQ` carries a new sequence number |
| **Timeout** | **No accepted `RES` within 1 s** of the `REQ` is a timeout. It is counted (`visionTimeouts`) and the pick cycle ends with `PR_VISION_FAULT` |
| **Retry after a timeout** | When the link is up, `ExecuteOrder` starts the next pick cycle, which sends a new `REQ` (rank 1, new sequence number). This repeats, one `REQ` per timeout, until one is answered in time, and then picking goes on |
| **Heartbeat** | The PLC sends `LIF` every 1 s. **3 s without a received `LIF` means the link is down.** The first `LIF` received afterwards means it is up again |
| **Link down** | No `REQ` is sent. A pending `REQ` is abandoned. Picking pauses; totes stay clamped |
| **Score** | A candidate needs a score of **60 or more** to be used. Lower is treated as no candidate (architecture section 14, question 2) |

### Vision simulator behavior (`SimulateVision`)

- **Item count:** it knows how many items remain in the source tote (`SimInputs.sourceItemsLeft`), which falls when the robot simulator completes a pick.
- **Reply time:** a random **150 to 600 ms** after a rank-1 `REQ`, plus `SimControl.visionExtraDelayMs`. Rank 2 and 3 are answered at once from the stored image.
- **Candidates:** up to `min(3, items left)`, ranked by score, best first. With probability `visionNoCandidateRatePct` the image holds no candidate even though items remain. Scores are 60 to 99, or 20 to 59 with probability `visionLowScoreRatePct`.
- **Link fault:** with `SimControl.visionLinkEnabled` = `FALSE` it neither sends nor reads telegrams, so the PLC sees both the timeout and the heartbeat loss.

```mermaid
sequenceDiagram
  participant P as PLC
  participant V as Vision simulator
  P->>V: REQ seq 42 rank 1
  Note over V: image taken, 150 to 600 ms
  V-->>P: RES seq 42 count 3 rank 1
  P->>V: REQ seq 43 rank 2
  V-->>P: RES seq 43 count 3 rank 2
  loop every 1 s
    P->>V: LIF
    V-->>P: LIF
  end
```

## 7. Robot link

The robot is a black box. **The PLC says what, never how:** it sends a target pose and a request; the robot decides the motion. The signals live in `RobotIf`: the structure `toRobot` (PLC to robot, written only from OB1) and `fromRobot` (robot to PLC, written only from OB30).

### Signals

| PLC to robot | Type | Meaning | Acknowledged by |
|---|---|---|---|
| `enable` | Bool | The robot may move | `ready` |
| `reset` | Bool | Clear a fault | `fault` falling |
| `pickRequest` | Bool | Pick at the pose below | `pickAck` |
| `pickPose` | x, y, z, rotation | Target pose. Stable while `pickRequest` is set | |
| `placeRequest` | Bool | Place the item at the order tote | `placeDone` |
| `abort` | Bool | Stop and return home | `inHome` |

| Robot to PLC | Type | Meaning |
|---|---|---|
| `ready` | Bool | Enabled and able to take a request |
| `fault` | Bool | The robot is in fault |
| `faultCode` | Int | Valid while `fault` is set. Example codes: 101 vacuum system, 102 axis, 103 internal stop |
| `pickAck` | Bool | Pose received, robot is moving |
| `pickDone` | Bool | The pick move finished. Valid together with `gripperVacuumOk` |
| `gripperVacuumOk` | Bool | A level, valid from `pickDone` until `placeDone`. `FALSE` at `pickDone` means a missed grasp; falling before `placeDone` means the item was lost |
| `placeDone` | Bool | The place move finished |
| `inHome` | Bool | The robot is at its home position |

Pose units: x, y, z in mm (`Int`), rotation in 0.1° (`Int`).

### The four-way handshake

**Every request is held until it is acknowledged and dropped when the acknowledgment arrives.** For `pickRequest` the four steps are: the PLC sets the request; the robot sets the acknowledgment; the PLC drops the request; the robot drops the acknowledgment. `placeRequest` follows the same pattern. `reset` and `abort` are held until the robot's answer (the fault falling, `inHome`) and are then dropped. `enable` is a level held for as long as the robot may move, and `ready` is its answer. The robot interface of `requirements.md` lists no separate acknowledgment for `placeRequest`; this draft uses `placeDone`, so `placeRequest` is held for the whole place move (architecture section 14, question 4).

```mermaid
sequenceDiagram
  participant P as PLC
  participant R as Robot
  P->>R: enable
  R-->>P: ready
  P->>R: pickRequest and pose, held
  R-->>P: pickAck
  Note over P,R: PLC drops pickRequest, robot drops pickAck
  R-->>P: pickDone and gripperVacuumOk
  P->>R: placeRequest, held
  Note over R: robot clears pickDone
  R-->>P: placeDone
  Note over P,R: PLC drops placeRequest, robot drops placeDone
```

### Step timeouts

**Every step has a timeout.** A timeout ends the pick cycle with `PR_ROBOT_FAULT`, latches the code 200 plus the step (table below) and sets `abort`.

| Step | Timeout |
|---|---|
| `enable` to `ready` | 2 s |
| `pickRequest` to `pickAck` | 1 s |
| `pickAck` to `pickDone` | 4 s |
| `placeRequest` to `placeDone` | 3 s |
| `reset` to `fault` cleared | 2 s |
| `abort` to `inHome` | 10 s |

These values are proposals. They leave room around the simulated move times below.

### Fault, abort and reset

1. The robot sets `fault` and `faultCode`. The PLC latches the code and sets `abort`.
2. The robot drives home and sets `inHome`. The PLC drops `abort`.
3. **The cell waits for the operator's `cmdReset`.** The PLC then sets `reset`, the robot clears `fault`, the PLC drops `reset`.
4. With `ready` set again, picking resumes with a fresh image.

### Robot simulator behavior (`SimulateRobot`)

The timeline of one cycle, with `SimControl.robotCycleTimeMs` = 2500 ms:

| Time after `pickRequest` | Event |
|---|---|
| 200 ms | `pickAck` |
| 1500 ms (60% of the cycle) | `pickDone`, with `gripperVacuumOk` set by the outcome |
| the PLC then sets `placeRequest` | |
| 1000 ms after `placeRequest` (40% of the cycle) | `placeDone`, and the scale rises by the outcome |

Each pick draws one outcome from the random generator, using the settable rates (default: success 92%, missed grasp 4%, dropped item 2%, double pick 2%), unless `SimControl.forceNextOutcome` is set:

| Outcome | What the robot shows | What the scale shows |
|---|---|---|
| **Success** | `gripperVacuumOk` stays set | Rises by one unit weight |
| **Missed grasp** | `gripperVacuumOk` is `FALSE` at `pickDone` | No change |
| **Dropped item** | `gripperVacuumOk` falls half-way through the place; `placeDone` still arrives | No change |
| **Double pick** | `gripperVacuumOk` stays set | Rises by two unit weights |

A successful pick or a double pick removes one or two items from the source tote. A dropped item and a missed grasp remove none from the vision simulator's count.

### What the simulator fixes where this specification leaves room

These are choices of `SimulateRobot` (batch 3f). `HandleRobot` (batch 5a) follows them.

| Item | Behavior |
|---|---|
| `enable` | A level. After 200 ms of `enable` the robot sets `ready`. With `enable` `FALSE` the robot does not move: `ready` is `FALSE` and a pick or place under way waits where it is. An abort still drives home |
| `ready` | `TRUE` while enabled, not in fault and not homing, and it stays `TRUE` through a normal pick and place |
| Requests | Read once per rise. A request still held from an earlier cycle is ignored until the PLC has dropped it |
| Retry after a missed grasp | After `pickDone` with `gripperVacuumOk` `FALSE`, a new `pickRequest` starts another pick. No `placeRequest` is needed |
| `pickAck` and `placeDone` | Dropped when the PLC drops the request they answer. `gripperVacuumOk` is held until `placeRequest` is dropped, so the PLC can read it when `placeDone` rises |
| Items and scale | Items leave the source tote at `pickDone`: one for a success, two for a double pick, floor 0 (so a double pick on the last item still weighs two). The scale rises at `placeDone`, only if an order tote is present |
| `abort` | Always runs the whole homing move of 1.5 s, also from rest: `inHome` falls, then rises. The robot clears `pickAck`, `pickDone`, `placeDone` and `gripperVacuumOk` |
| `reset` | Counts only while the robot is home. After 400 ms `fault` and `faultCode` clear. The cell logic must therefore send `abort` before `reset` after a fault, as the sequence above says |
| `injectRobotFault` | 101 to 103 sets `fault` at once and stops any motion. Other values and values given during a fault are dropped. The member is cleared when used |
| Random draw | One number per pick, whether or not the outcome is forced, so a run repeats with the same `randomSeed` |

### The PLC side of the handshake (`HandleRobot`, batch 5a)

`HandleRobot` owns `RobotIf.toRobot`. The pick cycle gives it three things: a level `reqEnable`, edges `startPick` (with a pose) and `startPlace`, and the operator's `cmdReset`. It gives back one-scan pulses `pickFinished` and `placeFinished`, each with the vacuum level at that moment, and the status flags `isReady`, `isOperating`, `isBusy`, `isFault`, `needsReset`.

| Rule | Behavior |
|---|---|
| Requests | Held until acknowledged, dropped on the acknowledgment, as in the four-way handshake above. `placeRequest` is held until `placeDone`, then dropped, and the block waits for `placeDone` to fall |
| Pick again | After `pickDone` with the vacuum `FALSE` (a missed grasp), `startPick` sends a new `pickRequest`; no place is needed |
| Lost item | A vacuum that falls while `placeRequest` is held is latched, and `placeFinished` reports `placeVacuumOk` = `FALSE`. A vacuum that is already `FALSE` when the place is to start (it was lost between the pick and the place) is reported at once in the same way, and no `placeRequest` is sent. `SimulateRobot` never raises this case, and the window is only one or two scans, so it cannot be provoked from a watch table in practice. No acceptance test covers it |
| Enable taken away | While a move is under way or an item is held, `reqEnable` = `FALSE` makes the block abort (no fault). In rest states it only waits |
| Fault | A robot fault latches its code (101 to 103), aborts, waits for the operator's `cmdReset`, sets `reset`, and waits for `fault` to fall |
| Step timeout | Latches the code **200 plus the step**, aborts, waits for `cmdReset`. If the abort or the reset itself times out, the block goes straight to waiting for `cmdReset` |
| Abort | Held until `inHome`, but not before 200 ms have passed, so that an `inHome` that is still high from before is not taken for the answer |

| Step | Timeout | Code |
|---|---|---|
| 1 `enable` to `ready` | 2 s | 201 |
| 2 `pickRequest` to `pickAck` | 1 s | 202 |
| 3 `pickAck` to `pickDone` | 4 s | 203 |
| 4 `placeRequest` to `placeDone`, and `placeDone` falling | 3 s | 204 |
| 5 `reset` to `fault` cleared | 2 s | 205 |
| 6 `abort` to `inHome` | 10 s | 206 |

Code 209 is an unknown state value.

## 8. Transport inside the PLC

`VisionLink` holds one channel per direction, `toVision` (written by OB1) and `fromVision` (written by OB30). **A channel is a single slot**, the reduced form of the ring buffer first planned (architecture section 16).

| Part | Detail |
|---|---|
| Channel | `typeTelegramChannel`: `text : String[48]`, `sentCount : DInt`, `readCount : DInt` |
| Sender | Only when `sentCount = readCount` (the slot is empty): writes `text`, **then** adds 1 to `sentCount`. If the slot is full it waits for the next scan |
| Receiver | Only when `sentCount <> readCount`: reads `text`, **then** sets `readCount := sentCount` |
| Writers | `text` and `sentCount` have the sender as their only writer, `readCount` the receiver. The two OBs therefore never write the same variable, and no locking is needed |

`VisionLink` also holds the last telegram sent and the last one taken in (for the watch table), the counters `malformedTelegrams`, `staleTelegrams` and `visionTimeouts`, and `linkUp`, all written from OB1. The log of every telegram (`VisionLog`) is dropped in the reduced form.
