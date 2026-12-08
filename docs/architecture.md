# Architecture

> **Status: the Phase 2 design (reviewed 2026-11-21; all nine defaults of section 14 accepted), with the differences of the build marked. Phases 3 to 6 are built and compile in TIA Portal; nothing has been run, because the installation of S7-PLCSIM was not approved.** Where the code differs from the design, the text says "as built" or "not built"; section 16 lists what the scope reduction of 2026-11-27 dropped. The blocks are written in the order of [`build_order.md`](build_order.md). The requirements the controller was built against are in [`requirements.md`](requirements.md), where the `FR-nn` and `AT-nn` numbers used throughout are defined. Section 14 lists the choices the requirements left open and the defaults taken. Companion documents: [`interface_spec.md`](interface_spec.md) (telegrams and handshakes) and [`io_list.md`](io_list.md) (every signal).

## 1. Phase 0 decisions

| Item | Decision |
|---|---|
| Engineering software | TIA Portal V21 (trial license), STEP 7 Professional |
| PLC simulation | S7-PLCSIM V21. **Not available:** the installation was requested and not approved (2026-12-08), so nothing has been run |
| CPU | S7-1500, **CPU 1516F-3 PN/DP**, article number 6ES7 516-3FP03-0AB0, firmware V4.1. This is the F variant, an F-CPU that can also run a safety program. An earlier version of this table named the standard CPU 6ES7 516-3AP03-0AB0, which the project does not use (corrected 2026-12-01). Nothing in the program depends on the F variant: no F-program and no fail-safe I/O are written, and the safe-stop latch (`GuardSafety`) is ordinary logic on ordinary inputs. TIA Portal generates the safety administration, an F-runtime group and the blocks `FOB_RTG1`, `Main_Safety_RTG1` and `Main_Safety_RTG1_DB` for an F-CPU; they are left as generated |
| Repository name | `s7-picking-cell-controller` |
| Hosting | A personal GitHub account |
| TIA Portal project files | The working project is kept outside this repository (it is binary and cannot be diffed). Block sources are exported as text into `src/`. The archive of the project as compiled on 2026-12-08 is in `project/` (`.zap21`); it has been compiled but never run |
| Vision link | **Decided 2026-11-21: the vision simulator runs as an FB inside the PLC** and exchanges the same 48-character telegrams through a DB. A TCP version with an external Python program is not planned; it would be reconsidered only if S7-PLCSIM turns out to reach external programs and there is time left |

The project was built in TIA Portal V21; S7-PLCSIM is not installed.

## 2. What this is, and what is simulated

An S7-1500 acts as the **cell controller** of a goods-to-person robotic piece-picking station. It brings source and order totes in and out, asks a vision system where to pick, tells a robot to execute the pick, checks the result on a scale, and recovers on its own from the ways picking fails.

**Everything runs in simulation. There is no hardware.** The robot and the vision system are black boxes simulated by blocks in this project. The conveyors, clamps and scale are simulated too. The robot and vision simulators answer through the same signals and telegrams a real device would use, so the control logic does not know it is talking to a simulation.

## 3. Layers and the simulation boundary

```mermaid
flowchart LR
  subgraph OB30["OB30, 10 ms: plant simulation only"]
    SP[SimulatePlant]
    SR[SimulateRobot]
    SV[SimulateVision]
  end
  subgraph OB1["OB1, main cycle"]
    MI[MapInputs] --> CC[ControlCell] --> MO[MapOutputs]
  end
  SP -- writes --> SI[(SimInputs)]
  SI -- "SIM_ENABLE = TRUE" --> MI
  IO[/"%I tags"/] -- "SIM_ENABLE = FALSE" --> MI
  MI --> CI[(CellIn)] --> CC
  CC --> CO[(CellOut)] --> MO
  MO -- "SIM_ENABLE = FALSE" --> Q[/"%Q tags"/]
  CO --> SP
  CC <--> RI[(RobotIf)] <--> SR
  CC <--> VL[(VisionLink)] <--> SV
```

- **One global constant, `SIM_ENABLE`,** selects where `MapInputs` reads from: the real `%I` tags or the `SimInputs` DB. `MapOutputs` writes the real `%Q` tags only when it is `FALSE`.
- **The control logic never reads `%I` or `%Q` directly.** It sees only `CellIn` and `CellOut`. A cross-reference check at the end proves it: `%I` and `%Q` tags may be referenced only from `MapInputs` and `MapOutputs`. This was checked first on the source text (2026-11-30): none of the 19 tags of `src/plc_tags.tsv` is referenced as a global tag, that is as a bare quoted name, in any source file other than `io_map.scl` (members of the data blocks have the same names, but they are written with their DB, as in `"CellIn".isSrcTotePresent`). The check in TIA Portal's cross-reference list was made on 2026-12-01: each of the 19 tags is referenced from exactly one block, the 7 inputs (read) from `MapInputs` and the 12 outputs (written) from `MapOutputs`, and from no other block ([`images/08_cross_reference_io.png`](images/08_cross_reference_io.png)).
- **The robot and vision links are not field I/O.** They are DBs (`RobotIf`, `VisionLink`) as if they were PROFINET I/O or a network connection. They do not go through `SIM_ENABLE`: the same DBs would be filled by a real driver.
- **Identification data** (tote IDs) is not discrete I/O. It always comes from `SimInputs`, a documented limitation: a real cell would read a barcode reader.
- **Why `MapInputs` is an FB, not an FC:** it holds state. It filters the scale reading and debounces the photo-eyes and clamp sensors. The guard inputs pass through undelayed. `MapOutputs` holds nothing and is an FC.

## 4. Organization blocks

| OB | Name | Role |
|---|---|---|
| **OB100** | `Startup` | Writes a startup record to `FaultLog`. Non-retentive data (the state machines, the instance DBs) is already back at its start values when it runs, and `GenerateRandom` seeds itself on its first call, so nothing else is needed here yet |
| **OB1** | `MainCycle` | Calls, in this order: `MapInputs`, `ControlCell`, `MapOutputs` |
| **OB30** | `PlantSimulation` | Cyclic interrupt, **10 ms**. The plant simulation only: `SimulatePlant`, `SimulateRobot`, `SimulateVision`. Kept apart from the control logic so the same control code would run against real I/O |
| **OB80** | `TimeError` | Logs to `FaultLog`; the CPU stays in RUN on the first overrun |
| **OB82** | `DiagnosticError` | Logs to `FaultLog` |
| **OB86** | `RackError` | Logs to `FaultLog` |
| **OB121** | `ProgrammingError` | Logs to `FaultLog` instead of letting the CPU stop. It does not yet say which error it was (`ob_setup.md`) |

Without OB80, a cycle-time overrun sends the CPU to STOP, and without OB121 a programming error does too. That is why the fault OBs exist.

## 5. Block inventory

Names follow Siemens' *Programming Style Guide* (UpperCamelCase blocks, FCs and FBs start with a verb, at most 24 characters). Every block uses **optimized access**.

| Block | Type | Language | Role |
|---|---|---|---|
| `MapInputs` | FB | SCL | Copies `%I` or `SimInputs` into `CellIn`. Scales and filters the scale reading |
| `DebounceSignal` | FB | SCL | Symmetric debounce of one Boolean with an on/off delay timer. Four instances in `MapInputs`. Added in Phase 3 |
| `MapOutputs` | **FC** | SCL | Copies `CellOut` to `%Q` when `SIM_ENABLE` is `FALSE`. An FC, not an FB as first planned: it has no state, so an instance DB would be empty. Changed in Phase 3 |
| `ControlCell` | FB | SCL | Supervisor: modes, the safe-stop pause reason, the outputs and the status, and the calls to everything below |
| `ExecuteOrder` | FB | SCL | Takes the one order given by `cmdAddOrder` (no queue) and drives it to completion (FR-01); reacts to each pick result (FR-03 to FR-06) |
| `RunPickCycle` | FB | SCL | One pick cycle: vision, robot, vacuum check, place, weight check (FR-02) |
| `ControlPosition` | FB | SCL | One tote position: request, arrival, stop, clamp, release. Two instances: source and order |
| `HandleVision` | FB | SCL | Builds `REQ`, parses `RES`, sequence check, 1 s timeout, `LIF` heartbeat and link status |
| `HandleRobot` | FB | SCL | The four-way handshake, step timeouts, fault, abort and reset sequences |
| `GuardSafety` | FB | **LAD** | Light curtain and door interlock: safe-stop latch, restart only when the guard is closed **and** reset is commanded. The interlock-heavy block shown in LAD |
| `CollectMetrics` | FB | SCL | **Not built (section 16).** Counters, picks per hour, success rate, mean time to recover, availability and downtime split |
| `ReportAlarms` | FB | SCL | **Not built (section 16).** Owns one `Program_Alarm` instance per fault and raises them with their associated values |
| `ClassifyWeight` | FC | SCL | Stateless: scale rise and unit weight in, result class out (section 9) |
| `BuildTelegram`, `ParseTelegram` | FC | SCL | **Replaced (section 16)** by `BuildReq`, `BuildRes`, `BuildLif`, `ParseNumber`, `FormatSigned` and `PadText` in `src/telegram_helpers.scl`: stateless conversion between fields and the 48-character telegram |
| `WriteFaultLog` | FC | SCL | Appends to the ring buffer `FaultLog`. Named for its one log: SCL cannot pass "a ring buffer of any element type", so a log of another element type would need its own writer. Renamed from `WriteLog` in Phase 3. The two other logs planned, `WcsLog` and `VisionLog`, were dropped (section 16): `FaultLog` is the only log |
| `SimulatePlant` | FB | SCL | Conveyors, clamps, tote arrival after 3 s, scale with ±2 g noise. Calls `SimulatePosition` twice |
| `SimulatePosition` | FB | SCL | One simulated tote position: arrival after the request, stop, clamp sensor with a 300 ms lag, release. Added in Phase 3 so the source and order positions share one block |
| `FormatDigits` | FC | SCL | Zero-padded text from a number, from standard string functions. Used for tote IDs and the numeric fields of the telegrams. Added in Phase 3 |
| `SimulateRobot` | FB | SCL | Answers the robot handshake; random outcomes with settable rates. Also moves the simulated field: items leave the source tote at `pickDone`, the order scale rises at `placeDone`. Written in Phase 3 (batch 3f); the choices it fixes are in `interface_spec.md` section 7 |
| `SimulateVision` | FB | SCL | Answers `REQ` with `RES` after 150 to 600 ms; heartbeat; settable faults |
| `GenerateRandom` | FB | SCL | A small seeded linear-congruential generator. S7-1500 SCL has no built-in random function, and a fixed seed makes test runs repeatable |

`ControlCell` calls `ExecuteOrder`, `RunPickCycle`, `ControlPosition`, `HandleVision`, `HandleRobot`, `GuardSafety` as **multi-instances** (their data lives in `ControlCell`'s own instance DB). `ControlPosition` is called twice, as `instSource` and `instOrder`.

**Timers** (`TON`) are declared in the `Static` section and **called unconditionally on every cycle, outside any `CASE`.** A timer called inside a `CASE` branch stops running the moment the state machine leaves that branch.

## 6. Data

### Global DBs (all optimized, non-retentive unless noted)

Rows marked **not built** were part of the design and were dropped in the scope reduction of 2026-11-27 (section 16).

| DB | UDT | Written by | Purpose |
|---|---|---|---|
| `CellIn` | `typeCellInputs` | `MapInputs` | The logic's whole view of the field: sensors, scale grams, tote IDs, guard state |
| `CellOut` | `typeCellOutputs` | `ControlCell` | Every actuator command the logic issues |
| `CellCmd` | `typeCellCommand` | Operator (watch table) | Mode request, step, reset, add order, manual-mode outputs |
| `CellStatus` | `typeCellStatus` | `ControlCell` | Mode, order, pick-cycle and position states, pause reason, active order, items picked, last result, the reason the last order was refused, the robot's handshake state, fault code and need for a reset, and the fault codes of the two tote positions |
| `OrderQueue` | `Array[0..9] of typeOrder` | `ExecuteOrder`, `ControlCell` | **Not built.** The order queue (FR-01); one order at a time instead |
| `Products` | `Array[0..4] of typeProduct` | Start values | **Not built.** Product ID and unit weight in grams; there is one product of 250 g, a constant of `ControlCell` |
| `RobotIf` | `typeRobotInterface` | Both sides, one writer per member | The robot handshake: a `toRobot` and a `fromRobot` structure |
| `VisionLink` | `typeVisionLink` | Both sides, one writer per member | One telegram slot per direction (to vision, from vision), with counters and the link status (`interface_spec.md` section 8) |
| `SimInputs` | `typeSimInputs` | `SimulatePlant` and `SimulateRobot` (`SimulateVision` only reads it) | The simulated field inputs |
| `SimControl` | `typeSimControl` | Operator (watch table) | Failure rates, delays and fault injection for the tests |
| `Metrics` | `typeMetrics` | `CollectMetrics` | **Not built.** The numbers of FR-08 |
| `FaultLog` | `typeFaultLog`: 32 slots of `typeFaultRecord` (time in ms, source OB, code, detail), `nextIndex`, `totalCount` | OB100, OB80, OB82, OB86, OB121 through `WriteFaultLog` | System and program faults. Non-retentive, so a restart clears it; making it retentive is an option if the log should survive a restart |
| `WcsLog` | ring buffer of `typeLogEntry` | `ExecuteOrder` | **Not built.** The reports to the warehouse control system (FR-06, order results) |
| `VisionLog` | ring buffer of `typeLogEntry` | `HandleVision`, `SimulateVision` | **Not built.** Every telegram, both directions, with a time stamp (the "vision log" of the demo) |

Instance DBs are named `Inst…` and are not listed.

### Data ownership and consistency

OB30 interrupts OB1 at any point, so two OBs must never write the same variable. **The rule: every variable has exactly one writing OB.**

- `SimInputs`, `RobotIf.fromRobot`, and `text` and `sentCount` of `VisionLink.fromVision`: written only from OB30. OB30 also writes `toVision.readCount`.
- `CellOut`, `RobotIf.toRobot`, `text` and `sentCount` of `VisionLink.toVision`, and the other members of `VisionLink` (counters, link status): written only from OB1. OB1 also writes `fromVision.readCount`.
- `SimControl` and `CellCmd`: set by the operator from a watch table or a screen. The logic only clears a command bit after using it, and always from one OB: `ControlCell` (OB1) clears `cmdReset`, `cmdStep` and `cmdAddOrder`, and `SimulateRobot` (OB30) clears `forceNextOutcome` and `injectRobotFault`.
- **Telegram channels:** the sender writes the telegram into `text` first and adds 1 to `sentCount` last; the receiver reads `text` only when `sentCount` differs from `readCount`, then sets `readCount`. Each member has one writer. This is the single-slot form of the single-producer, single-consumer buffer first planned (a ring buffer of eight slots, dropped in section 16) and needs no locking.
- **`FaultLog` has several writing OBs, an exception to the rule above.** OB100, OB80, OB82, OB86 and OB121 can interrupt each other or OB1 between two statements of `WriteFaultLog`. Two records may then land in the same slot and one is lost or mixed. This is accepted for a diagnostic log, with two limits: the slot is written before `nextIndex` advances, and `nextIndex` is checked against the array bounds before every use, so a collision can never write outside the array or stop the CPU. A strict version would bracket the write with `DIS_AIRT` and `EN_AIRT`, which delay interrupts for the few microseconds the write takes.
- **A copy of a structure is not atomic.** `MapInputs` may be interrupted by OB30 halfway through reading `SimInputs`, so two signals can come from two different 10 ms instants. The logic is written so that no decision depends on two simulated signals being from the same instant.

## 7. State machines

State machines are `CASE` on an `Int` state with **named constants** (`UPPER_SNAKE_CASE`), because TIA Portal has no enumeration type and a tag can hold any value of its base type. **Every `CASE` has an `ELSE`** that moves to a safe state. In the control blocks: `ControlPosition` and `HandleRobot` latch a fault, `RunPickCycle` ends the cycle with a robot fault, `ControlCell` goes to Stop, `ExecuteOrder` finishes the order and releases the totes, and `HandleVision` returns to idle.

### Cell modes (`ControlCell`)

| Mode | Behavior |
|---|---|
| **Auto** | Runs the current order; a second order waits for it (no queue, section 16) |
| **Step** | Totes are handled automatically; the pick cycle starts only on each `cmdStep`. For commissioning |
| **Manual** | The operator drives conveyors, stops and clamps from `CellCmd`. Interlocked: no clamp without a tote present. The robot is not enabled |
| **Stop** | All motion stops, the robot is aborted if it is moving, the order is held. Returning to Auto resumes it |

Modes are requested through `CellCmd.reqMode`. A mode change is accepted only when no robot move is in flight, except Stop, which is always accepted (see "Mode rule as built" below).

**Pause conditions** override Auto and Step. Except for the safe stop and Stop mode, they never interrupt a robot move already in flight; they block the *next* pick cycle, and totes stay clamped. The safe stop and Stop mode take the robot's enable away, and that aborts a move in flight:

| Condition | Pause reason (`CellStatus.pauseReason`) |
|---|---|
| Waiting for a tote while an order is active, or a tote position in fault | **Starved** (1) |
| Vision link down (a timeout with the link up is a retry, see `VISION_FAULT` below) | **Vision** (2) |
| The robot handshake is not ready: enable or ready awaited, an abort, a fault or a reset under way | **Robot** (3) |
| Safe-stop latch set | **Safety** (4) |

`ExecuteOrder` works out reasons 1 to 3, and only while the mode is Auto or Step, no pick cycle is under way, and the order is being picked, its totes are being fetched, or the empty source tote is being released (not while the order finishes): a cycle in progress is not a pause. While totes are fetched or the source tote is released the reason is always 1. While picking it checks a tote not clamped, then the vision link, then the robot. `ControlCell` shows reason 4 whenever the latch is set, in any mode, with or without an order. These are pause reasons, not downtime: nothing adds up time per reason, because the metrics are not built (section 16).

**The reset** is the one-scan pulse `CellCmd.cmdReset`. The safe-stop latch, `HandleRobot` and both tote positions all read it, and each takes it only in the state where it waits for one: the latch when both guards are closed, `HandleRobot` in `HS_WAIT_RESET` (state 80), a tote position in `POS_FAULT`. `ControlCell` clears the bit at the end of the scan whether anyone used it or not. A pulse that arrives while none of them can use it is therefore lost, for example while the robot is still homing after an abort (`HS_ABORTING`, up to 10 s): give the reset again once the robot waits for it. `CellStatus.robotNeedsReset` is `TRUE` when the robot waits for the reset, and `CellStatus.robotState` shows the state of the handshake (`io_list.md` section 8). An edge-triggered reset is also what keeps a reset that stays set (forced in a watch table, for example) from restarting the cell by itself after a guard closes (`guard_safety_lad.md`).

### Pick cycle (`RunPickCycle`)

```mermaid
stateDiagram-v2
  [*] --> IDLE
  IDLE --> REQUEST_VISION : start
  REQUEST_VISION --> WAIT_VISION : REQ sent
  REQUEST_VISION --> DONE : link down, result VISION_FAULT
  WAIT_VISION --> SEND_PICK : valid RES, score 60 or more
  WAIT_VISION --> DONE : count 0 or score under 60, result NO_CANDIDATE
  WAIT_VISION --> DONE : no RES in time, result VISION_FAULT
  SEND_PICK --> WAIT_PICK : pick requested
  WAIT_PICK --> SEND_PLACE : pick done, vacuum OK
  WAIT_PICK --> DONE : pick done, vacuum not OK, result MISSED
  SEND_PLACE --> WAIT_PLACE : place requested
  WAIT_PLACE --> SETTLE : place done, vacuum OK
  WAIT_PLACE --> DONE : vacuum lost, result DROPPED
  SETTLE --> DONE : after 500 ms the rise is classified, result PICKED, DOUBLE, DROPPED or WEIGHT_MISMATCH
  DONE --> IDLE : result read by ExecuteOrder
```

The diagram is as built (batch 5a). The first design drew separate states for the acknowledgments (`WAIT_PICK_ACK`, `WAIT_PICK_DONE`, `WAIT_PLACE_DONE`), for the evaluation of the vision answer (`EVALUATE`) and for the weight check (`CHECK_WEIGHT`); the code merges them, because `HandleRobot` and `HandleVision` already run the handshakes and the timeouts. In `SEND_PICK`, `WAIT_PICK`, `SEND_PLACE` and `WAIT_PLACE`, a robot fault ends the cycle with `ROBOT_FAULT`, and a robot that loses its enable (or does not answer within the 8 s guard) ends it with `ABORTED`. Result codes (the numbers are the same in `RunPickCycle` and `ExecuteOrder`):

| Code | Name | Meaning |
|---|---|---|
| 0 | `PR_NONE` | No result yet |
| 1 | `PR_PICKED` | One item arrived in the order tote |
| 2 | `PR_MISSED` | Vacuum not OK at `pickDone` |
| 3 | `PR_DROPPED` | Vacuum lost between the pick and the place or during it, or nothing arrived |
| 4 | `PR_DOUBLE` | Two items arrived |
| 5 | `PR_NO_CANDIDATE` | No candidate, or one scoring under 60 |
| 6 | `PR_VISION_FAULT` | No answer in time, or the link is down |
| 7 | `PR_ROBOT_FAULT` | Robot fault or a handshake timeout |
| 8 | `PR_WEIGHT_MISMATCH` | The rise fits no band |
| 9 | `PR_ABORTED` | The robot was stopped without a fault (enable dropped); added in batch 5a |

`RunPickCycle` has no robot or vision wiring of its own: it takes the outputs of `HandleVision` and `HandleRobot` as inputs and `ControlCell` connects them. If the vision link is down at the start it ends at once with `VISION_FAULT`. A vacuum that is fine while the scale shows no rise is also `DROPPED`.

**A pick cycle that starts after a success, a drop, a double pick or a fault always asks for a fresh image** (`rank` 1). Only a retry after a missed grasp asks for the next-ranked candidate of the same image. See `interface_spec.md` section 3.

### Order execution (`ExecuteOrder`)

States as built: `IDLE`, `GET_TOTES`, `PICKING`, `RELEASE_SOURCE`, `FINISH`, `FLAGGED_FINISH`. The first design had `REQUEST_TOTES` and `WAIT_TOTES`; the code merges them into `GET_TOTES`. It takes the one order given by `CellCmd.cmdAddOrder` (there is no queue and no `QUEUED` state, see section 16), requests and clamps a source tote and an order tote, and starts pick cycles until the number of items reaches the quantity. Each result is handled as follows. Alarms (`Program_Alarm`) and the `WcsLog` report are left out (section 16): the counters and `CellStatus` show what happened.

| Result | Action as built | Counter |
|---|---|---|
| `PICKED` | Count one item; reset all streaks | `statPicks` |
| `MISSED` (FR-03) | Retry with the next-ranked candidate of the same image; after **3 consecutive misses**, or when the rank would pass 3, request a fresh image | `statMisses` |
| `DROPPED` (FR-04) | Count it, request a fresh image, continue | `statDrops` |
| `DOUBLE` (FR-05) | Count two items. If that is more than the order needs, flag the order tote (the manual-check lamp lights), release both totes and finish the order as flagged (`FLAGGED_FINISH`). There is no outfeed reason code | `statDoublePicks`, `statOrdersFlagged` |
| `NO_CANDIDATE` (FR-06) | Ask for a fresh image again. After **3 empty fresh images in a row** (the first and two more), declare the source tote **empty**, release it and request the next one. Only an answer to a fresh image (rank 1) counts: a rank 2 or 3 answer only means the image had no further candidate | `statNoCandidates`, `statEmptyTotes` |
| `VISION_FAULT` (FR-07) | The pick cycle ends and the next cycle starts as soon as the vision link is ready, with a fresh image. With the link up that is at once, so a timeout is a retry, one request per second: the pause reason stays 0, and only `lastResult` (6) and `statVisionFaults` show it. With the link down the pause reason is 2 until the link is back. A late `RES` is discarded by `HandleVision` | `statVisionFaults` |
| `ROBOT_FAULT` (FR-07) | The next cycle waits until `HandleRobot` is ready again (its abort and reset sequence, with the operator's reset), then asks for a fresh image | `statRobotFaults` |
| `WEIGHT_MISMATCH` | Treated as an unclassifiable result: the order tote is flagged and the order finishes as flagged | `statWeightMismatches`, `statOrdersFlagged` |
| `ABORTED` | The robot was stopped without a fault (safe stop, or a mode change to Stop). A fresh image is asked for; nothing is counted | none |

### Tote position (`ControlPosition`)

States: `EMPTY`, `REQUESTED`, `ARRIVING`, `AT_STOP`, `CLAMPING`, `CLAMPED`, `RELEASING`, `LEAVING`, plus `MANUAL` and `FAULT` (added in Phase 3). The stop is extended before arrival; the clamp closes only with a tote present and stopped; the out conveyor runs for a fixed time after release. The manual-check lamp is not part of this block: `ExecuteOrder` drives it (`lampManualCheck`).

How the states run, as built in Phase 3:

- **Outputs follow the state** and are set on every scan. The stop is extended in every state except `LEAVING`; it retracts only to let a tote go, and only after the clamp has opened.
- **`REQUESTED`** holds the request line for 200 ms (OB30 runs every 10 ms and must see it) and runs the in-feed. **`ARRIVING`** waits for the photo-eye, with a 15 s timeout.
- **Release** is `RELEASING` (clamp opens, wait for the sensor) then `LEAVING` (out-feed runs; the position is `EMPTY` again 2 s after the photo-eye clears). A tote that does not clear within 10 s is a fault.
- **`reqTote` is edge-triggered**, so a held `TRUE` does not order a second tote. `reqClamp` and `reqRelease` are levels; release wins.
- **`MANUAL`**: the supervisor drives the outputs itself. On leaving Manual (to Auto, Step or Stop), the position takes the state the sensors show (empty, tote at the stop, tote clamped), and its stop and clamp commands follow the sensors throughout Manual, so that none of them is stale on the way out. After a fault reset it also takes the state the sensors show, but stop and clamp keep their last command, so that a clamped tote stays clamped.
- **The tote ID** is read on the rising edge of the presence signal, because `MapInputs` does not debounce IDs.

| Fault code | Meaning |
|---|---|
| 1 | No tote within 15 s of the request |
| 2 | The clamp sensor did not follow the clamp command (3 s) |
| 3 | The photo-eye lost a tote that should be there |
| 4 | The clamp sensor dropped while the clamp is commanded |
| 5 | The clamp sensor did not release (3 s) |
| 6 | The tote did not clear the position (10 s) |
| 9 | Unknown state value |

As built in batch 5b, `ControlCell` has all four modes and wires `ExecuteOrder`, `RunPickCycle`, `HandleVision`, `HandleRobot` and the two positions. The safe-stop latch (`GuardSafety`, Phase 6, built by hand in LAD, see [`guard_safety_lad.md`](guard_safety_lad.md)) stops the cell as described below; the pause reason 4 is shown even when no order is active.

**`ExecuteOrder` as built (reduced, section 16):** one order at a time, no queue. `CellCmd.cmdAddOrder` is taken when the cell is free and stays set until then, so a second order waits for the first: a queue one order deep. A quantity under 1 or over 999, or an empty product ID, is refused and the command cleared; `CellStatus.orderRefused` says why (1 quantity, 2 product ID) until the next order is taken. An order is taken in any mode, Stop and Manual included; work starts only in Auto and Step. Both totes are clamped before the first pick; the source tote is requested whenever its position is empty. Counters are statics of the instance (`InstControlCell`, `instExec`): `statPicks`, `statMisses`, `statDrops`, `statDoublePicks`, `statNoCandidates`, `statEmptyTotes`, `statVisionFaults`, `statRobotFaults`, `statWeightMismatches`, `statOrdersDone`, `statOrdersFlagged`. The one product weighs 250 g (a constant of `ControlCell`). A flagged order lights the manual-check lamp until the next order is taken. `PR_ABORTED` and a vision or robot fault ask for a fresh image and are not counted as picks or misses.

**Mode rule as built:** a mode change waits while a robot move is in flight, except **Stop**, which is always accepted and aborts the move: `HandleRobot` loses its enable. Returning to Auto resumes the order with a fresh image.

### Safe stop (`GuardSafety`, LAD)

The latch sets when `isLightCurtainClear` or `isDoorClosed` is `FALSE` (a broken wire reads as `FALSE`, so a fault is safe). In the same cycle `ControlCell` drops the robot `Enable`, stops the conveyors and opens no clamp. **Restart needs both inputs `TRUE` and a rising edge of `CellCmd.cmdReset`.** While the latch is set the pause reason is 4 (**Safety**); no downtime is accumulated, because the metrics are not built (section 16).

**This is a baseline that shows the sequence, not a safety function.** A real cell implements it in a safety PLC or safety relay with rated devices. The README says so.

## 8. Failure handling at a glance

| Requirement (see [`requirements.md`](requirements.md)) | Where it is implemented |
|---|---|
| FR-01 order execution | `ExecuteOrder`, `ControlPosition` (no `OrderQueue`) |
| FR-02 pick cycle | `RunPickCycle`, `HandleVision`, `HandleRobot`, `ClassifyWeight` |
| FR-03 to FR-06 | the result table in section 7 |
| FR-07 link and robot faults | `HandleVision`, `HandleRobot`, pause reasons in `ExecuteOrder` and `ControlCell` |
| FR-08 metrics | Not built (section 16); the counters of `ExecuteOrder` stand in |
| FR-09 modes | `ControlCell` |
| Safety baseline | `GuardSafety`, `ControlCell` |

## 9. Weight check

Unit weight `w` is the constant `UNIT_WEIGHT_G` (250 g) of `ControlCell`; there is no `Products` table (section 16). The scale rise `d` after the place is classified by `ClassifyWeight`:

| Result | Condition |
|---|---|
| `UNCHANGED` | `d < 0.3 w` |
| `ONE_ITEM` | `0.7 w <= d <= 1.3 w` (the ±30% of FR-02 in `requirements.md`) |
| `TWO_ITEMS` | `1.4 w <= d <= 2.6 w` (±30% of `2 w`) |
| `MISMATCH` | anything else |

`MapInputs` filters the scale with a short moving average, and the pick cycle waits for the reading to settle before it classifies.

## 10. Alarms

> **Not built (section 16); the design is kept below.** In this build the counters of `ExecuteOrder`, the pause reason and the fault codes show the same events.

One `Program_Alarm` instance per fault, with the tote ID or order ID as associated values. Alarm texts are kept in the PLC alarm text lists.

| Alarm | Raised when | Associated values |
|---|---|---|
| `MissedGraspRetries` | 3 consecutive missed grasps | order ID, source tote ID |
| `ItemDropped` | A drop is detected | order ID, source tote ID |
| `DoublePickOvershoot` | A double pick would overshoot the order | order ID, order tote ID |
| `SourceToteEmpty` | No candidate after the double re-request | order ID, source tote ID |
| `VisionTimeout` | No `RES` within 1 s | order ID, sequence number |
| `VisionLinkDown` | 3 s without `LIF` | order ID |
| `RobotFault` | Robot `Fault` set | order ID, fault code |
| `RobotStepTimeout` | A handshake step times out | order ID, step number |
| `WeightMismatch` | The weight class is `MISMATCH` | order ID, order tote ID |
| `SafeStop` | Safe-stop latch set | none |

## 11. Metrics

> **Not built (section 16); the definitions are kept as the design.** Only the counters of `ExecuteOrder` exist. `cmdClearMetrics` is still a member of `CellCmd` but nothing reads it.

| Metric | Definition |
|---|---|
| Counters | `picks`, `misses`, `drops`, `doublePicks`, `noCandidate`, `emptyTotes`, `visionTimeouts`, `robotFaults`, `weightMismatches`, `staleTelegrams`, `malformedTelegrams` |
| Picks per hour | Items confirmed by weight, divided by the time the cell was in Auto or Step with an order active, scaled to one hour |
| First-attempt success rate | Of all pick cycles that start from a fresh image (the first attempt for an item), the share that ended in `PICKED` |
| Mean time to recover, per failure type | For each of miss, drop, double pick, no candidate, vision fault, robot fault: the time from detecting the failure until the next `PICKED`, averaged |
| Cell availability | `1 - downtime / active time`, where active time is the time in Auto or Step with an order active |
| Downtime split | Starved, Vision, Robot, Safety, each in seconds |

Time is taken from a free-running millisecond counter, not from the OB cycle.

## 12. Timing constants

Two are global constants in the tag table `TagsConfig` (`SIM_ENABLE` and `OB30_INTERVAL_MS`). The others are constants of the block that uses them (`VAR CONSTANT`) or members of `SimControl`, as the last column says. The values below are this draft's proposals.

| Constant | Value | Source | Defined in |
|---|---|---|---|
| OB30 interval | 10 ms | Requirements | `TagsConfig`: `OB30_INTERVAL_MS` |
| Tote arrival after a request | 3 s | Requirements | `SimControl.toteArrivalMs` |
| Robot pick cycle | 2.5 s | Requirements | `SimControl.robotCycleTimeMs` |
| Vision reply time | 150 to 600 ms | Requirements | `SimControl.visionMinMs`, `visionMaxMs` |
| Vision response timeout | 1 s | Requirements | `HandleVision`: `REPLY_TIMEOUT` |
| Heartbeat period and link-down time | 1 s, 3 s | Requirements | `SimulateVision`: `HEARTBEAT_MS`; `HandleVision`: `HEARTBEAT_PERIOD`, `LINK_TIMEOUT` |
| Robot step timeouts: `PickAck` / `PickDone` / `PlaceDone` | 1 s / 4 s / 3 s | Proposed | `HandleRobot`: `PICK_ACK_TIMEOUT`, `PICK_DONE_TIMEOUT`, `PLACE_DONE_TIMEOUT` |
| Robot `Ready` after `Enable`, fault clear after `Reset`, `InHome` after `Abort` | 2 s, 2 s, 10 s | Proposed | `HandleRobot`: `READY_TIMEOUT`, `RESET_TIMEOUT`, `ABORT_TIMEOUT` |
| Scale settle time before the weight check | 0.5 s | Proposed | `RunPickCycle`: `SETTLE_TIME` |
| Wait before `InHome` counts after an `Abort` | 200 ms | Proposed | `HandleRobot`: `ABORT_SETTLE_TIME` |
| Guards and position timeouts | see the block | Proposed | `RunPickCycle`: `VISION_GUARD_TIME`, `ROBOT_GUARD_TIME`; `ControlPosition`: `ARRIVAL_TIMEOUT`, `CLAMP_TIMEOUT`, `OPEN_TIMEOUT`, `LEAVE_TIMEOUT`, `OUT_RUN_TIME`, `REQUEST_HOLD_TIME` |

## 13. Tests

Each acceptance test of [`requirements.md`](requirements.md) is driven from `SimControl` and `CellCmd` in a watch table. No external program is needed. **Nothing has been run** (the installation of S7-PLCSIM was not approved). AT-08, the 30-minute run, and the metrics watch table are dropped (section 16); the rest is the plan, not done.

| Test | How it is provoked |
|---|---|
| AT-01 | Default rates, an order of 10 |
| AT-02 | `missRatePct` = 100 for five picks, then restored. The cell asks for a fresh image after 3 misses in a row: the first attempt and two retries (rank 2 and 3) |
| AT-03 | `sourceToteItems` = 6 for the next source tote, order of 10 |
| AT-04 | `visionExtraDelayMs` = 2000. The PLC times out after 1 s and asks again. The simulator keeps one reply, and the new request replaces the old one, so no late `RES` reaches the PLC in this test |
| AT-05 | `visionLinkEnabled` = `FALSE` for 10 s. The request left in the channel is answered when the link returns, with a sequence number the PLC no longer waits for: this is the test of the late-`RES` rule |
| AT-06 | `forceNextOutcome` = double pick on the last item |
| AT-07 | Simulated light-curtain input broken mid-pick |
| AT-08 | 30-minute run at default rates (dropped, section 16) |
| EX-01 | `injectRobotFault` set to 101 in the middle of a pick (an extra test) |

The robot-fault path of FR-07 has no acceptance test among the eight. This draft adds one extra test, **EX-01** (`injectRobotFault` set mid-pick, defined in `requirements.md`), to be run beside them; the full test report was dropped (section 16).

A saved **Trace** records the robot handshake bits and the pick-cycle state through one pick. One **watch table per subsystem**: cell, positions, vision, robot, simulation control.

## 14. Open questions for review

Each has a default this draft already follows. All nine were accepted; 7 and 8 became moot when metrics and products were left out (section 16).

1. **How "next candidate" works (FR-03).** The `RES` telegram of `requirements.md` carries only the *best* candidate, and three candidates do not fit in 48 characters. **Default:** `REQ` carries a `rank` (1 to 3). Rank 1 means "take a fresh image, return the best". Rank 2 or 3 means "return the 2nd or 3rd best of the image you already took". `RES` carries the candidate count and the rank it answers.
2. **A candidate scoring below 60 (FR-02).** The requirements say a candidate needs a score of 60 or more but not what happens otherwise. **Default:** candidates are ranked by score, so if the best is below 60 all are. That counts as "no candidate" (FR-06).
3. **Weight bands (section 9).** The requirements fix only the one-item band (±30%). **Default:** the other bands in section 9, and a rise outside every band is a `WEIGHT_MISMATCH` that flags the order tote.
4. **The acknowledgment of `PlaceRequest`.** The requirements list no `PlaceAck` signal. **Default:** `PlaceDone` is the acknowledgment (see `interface_spec.md` section 7).
5. **Number padding in telegrams.** The requirements say fields are padded with spaces. **Default:** text fields are left-justified and space-padded; **numeric fields are zero-padded on the left** (and signed where needed), because zero-padded digits convert reliably; unused trailing characters are spaces.
6. **Operator commands.** HMI is a stretch goal. **Default:** all commands, including the safety reset, come from `CellCmd` through a watch table, not from physical buttons.
7. **Metric definitions (section 11).** The requirements name the metrics but not their exact definitions. **Default:** section 11.
8. **Defaults the requirements leave out.** The vision no-candidate-with-items-left rate defaults to **0%** (settable); the source tote starts with **50** items; products are generic examples (a few with weights from 100 to 500 g).
9. **No Python in this design.** With the vision simulator inside the PLC there is no external program, so there is no `tools/` folder. The Phase 1 connectivity spike (a TCP echo server) is not part of the repository, because nothing uses it. The vision-link phase (Phase 4) therefore tests the telegram logic, sequence check and timeout with `SimControl` rather than a Python server.

## 15. To verify when the first blocks are compiled

These rest on documentation or memory, not on a compile in V21:

- ~~`Chars_TO_Strg` and `Strg_TO_Chars`~~ (telegrams are `Array[0..47] of Char`, parsed as `String`). **Compiles in V21** (spike file `TestFunctions.scl`, 2026-11-23). Behavior on a running CPU is not yet checked.
- ~~The millisecond counter function (`TIME_TCK`)~~ for the metrics. **Compiles in V21**, same spike file; runtime behavior not yet checked.
- ~~`Program_Alarm`: the number of associated values, and one instance per alarm.~~ Moot: alarms are not built (section 16).
- Whether the project downloads to S7-PLCSIM as an F-CPU without further steps for the safety program. The safety program compiles and its consistency check passes (2026-12-01); nothing has been downloaded.
- Whether S7-PLCSIM runs a CPU with central I/O modules configured. The real-I/O branch needs real `%I`/`%Q` addresses to compile, so the rack carries a digital input, a digital output and an analog input module (types chosen in the hardware catalog in Phase 3).
- ~~Whether moving a block between source files and generated blocks keeps comments and the optimized-access attribute.~~ **Yes** for import: comments, optimized access and start values survived (checked 2026-11-23). The export back also keeps them (see below).

Learned while compiling the first blocks (2026-11-23):

- An **FC** interface takes no string length: `digitsText : String`, not `String[10]`. The length comes from the caller's variable. FB interfaces accept `String[n]`.
- A hardware compile of the CPU reports `At least one user must have the following runtime right: Full access` while access control is enabled with no user. The software blocks compile without it. Fixed for the simulation by **Protection & Security > Access control > Disable access control** (see `build_order.md`).
- The export back to `src/` round-trips: the 21 blocks match apart from whitespace and the quotes TIA puts around a called block's name.


## 16. Scope reduction of 2026-11-27

The project began as a way to learn TIA Portal in about 20 hours and had grown well past that. Phases 4 to 6 are therefore built in a **reduced form** that keeps what a commissioning engineer is asked about (telegram communication with a heartbeat and a timeout, recovery from a failed pick, a safety interlock in LAD) and drops the rest. Phases 7 and 8 shrink to one demonstration.

| Phase | Built | Dropped |
|---|---|---|
| 4 Vision | `REQ`, `RES` and `LIF` telegrams, sequence and rank check, 1 s timeout, heartbeat and link status, the vision simulator | A ring buffer of eight slots (one slot per direction instead, see `interface_spec.md` section 8), `VisionLog` |
| 5 Order | One order at a time, `HandleRobot`, `RunPickCycle`, `ExecuteOrder`: retry with rank 2 and 3 after a missed grasp, dropped item, double pick with the manual-check lamp, a new source tote when one runs empty | The order queue, `Products`, the reports to the warehouse system, `Metrics` |
| 6 Safety | `GuardSafety` in LAD: a latch that stops the cell when the light curtain or the door opens and restarts only when both are closed and a reset is commanded | |
| 7 and 8 | One recorded demonstration run and a demo script in the README | `CollectMetrics`, `ReportAlarms`, the 30-minute test, the full test report |

Two changes to this document follow from it. The telegrams are kept as `String[48]` in the PLC, not `Array[0..47] of Char`: the standard string functions then do all the work (`MID`, `FIND`, `CONCAT`), with no character loops. The two earlier planned blocks `BuildTelegram` and `ParseTelegram` became the small functions `BuildReq`, `BuildRes`, `BuildLif`, `ParseNumber`, `FormatSigned` and `PadText` in `src/telegram_helpers.scl`.
