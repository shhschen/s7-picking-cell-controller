# s7-picking-cell-controller

An S7-1500 **cell controller for a goods-to-person robotic piece-picking station**, written in SCL for TIA Portal V21. It brings source and order totes in and out, asks a vision system where to pick, tells a robot to execute the pick, checks the result on a scale, and is meant to recover on its own from the ways picking fails.

Everything is designed to run in simulation, with no hardware. The robot, the vision system, the conveyors, the clamps and the scale are simulated by blocks in the project. They answer through the same signals and telegrams a real device would use, so the control logic does not know it is talking to a simulation.

## Status

Work in progress. Be aware of what is and is not done:

- **Done, and compiling in TIA Portal V21 for a CPU 1516F-3 PN/DP (an F-CPU, used without a safety program of its own):** the interface design, the data types and data blocks, the simulated plant, robot and vision system, the input/output mapping, the telegram handling of the vision link, the robot handshake, one pick cycle with its vacuum and weight checks, order execution with the recovery rules for a missed grasp, a dropped item, a double pick, an empty tote and vision or robot faults, the safe-stop latch (written in ladder logic), the fault log and the organization blocks.
- **Not done: nothing has been run yet.** The installation of S7-PLCSIM was requested and not approved, so no behavior has been verified beyond the compiler and the consistency check of the safety administration. Every statement about how the cell behaves describes the design, not an observed run.
- **Left out on purpose** to keep the scope small (`docs/architecture.md`, section 16): an order queue (one order at a time), a product table (one product, 250 g), the warehouse-system report, metrics, `Program_Alarm` alarms, a telegram log and a long-run test.

The safe-stop block is a **baseline that shows the sequence, not a safety function.** A real cell does this in a safety PLC or a safety relay with rated devices.

This README will say so until that changes.

## How the blocks fit together

Two organization blocks do all the work. **OB1** runs the control logic on every scan. **OB30** runs the simulated devices every 10 ms. They never write the same variable: the blocks talk through global data blocks, and every variable has exactly one writing OB. There are two exceptions: the operator's command bits are set from outside and cleared by one OB, and `FaultLog` can be written from several OBs (`docs/architecture.md`, section 6). The control logic only sees `CellIn` and `CellOut`, and the robot and the vision system through `RobotIf` and `VisionLink`, as if they were real devices.

```mermaid
flowchart TB
  subgraph OB1["OB1 MainCycle, every scan: MapInputs, ControlCell, MapOutputs"]
    direction TB
    MI["MapInputs<br/>field or simulated inputs in"] --> GS
    subgraph CC["ControlCell, the supervisor: modes, outputs, status, and it calls these blocks"]
      direction TB
      GS["GuardSafety (LAD)<br/>safe-stop latch"]
      EO["ExecuteOrder<br/>what to do next"]
      RP["RunPickCycle<br/>one pick"]
      CP["ControlPosition x2<br/>source and order tote"]
      HV["HandleVision<br/>telegrams"]
      HR["HandleRobot<br/>handshake"]
      GS --> EO
      EO --> RP
      EO --> CP
      RP --> HV
      RP --> HR
    end
    CC --> MO["MapOutputs<br/>outputs out to field or simulation"]
  end

  SI[("SimInputs")]
  VL[("VisionLink")]
  RI[("RobotIf")]

  MI --- SI
  HV <--> VL
  HR <--> RI

  subgraph OB30["OB30 PlantSimulation, every 10 ms: the simulated devices"]
    direction LR
    SP["SimulatePlant<br/>tote positions, scale"]
    SV["SimulateVision<br/>answers REQ with RES"]
    SR["SimulateRobot<br/>answers the handshake"]
  end

  SI --- SP
  VL <--> SV
  RI <--> SR

  classDef ctl fill:#dbeafe,stroke:#1d4ed8,color:#000
  classDef sim fill:#fef3c7,stroke:#b45309,color:#000
  classDef data fill:#e5e7eb,stroke:#4b5563,color:#000
  class MI,MO,GS,EO,RP,CP,HV,HR ctl
  class SP,SR,SV sim
  class SI,RI,VL data
```

Blue is control logic, yellow is simulation, grey is a global data block. `ControlCell` is a function block that contains the blocks drawn inside its box: it calls each of them once per scan, in the order `GuardSafety`, `ExecuteOrder`, `RunPickCycle`, `HandleVision`, `HandleRobot`, then the two `ControlPosition` instances. The arrows inside the box show who gives work to whom, not the call order.

| Block | Role |
|---|---|
| `MapInputs`, `MapOutputs` | The only blocks that touch `%I` and `%Q`. They fill `CellIn` and drain `CellOut`; a constant `SIM_ENABLE` chooses between real I/O and the simulation |
| `ControlCell` | The supervisor: modes (Stop, Auto, Step, Manual), the wiring of the blocks below, the outputs and the status |
| `ExecuteOrder` | Runs one order: gets both totes, starts pick cycles, reacts to each result (retry, fresh image, flag, empty tote), lets the totes go |
| `RunPickCycle` | One pick: ask vision, pick, check the vacuum, place, check the vacuum, check the weight. Ends with a result code |
| `HandleVision` | Builds the request, checks and parses the answer (sequence number, rank, range), times out, sends a heartbeat |
| `HandleRobot` | The four-way handshake with a timeout on every step, and the fault, abort and reset sequence |
| `ControlPosition` | One tote position: request, arrival, stop, clamp, release. Used twice |
| `GuardSafety` | The light-curtain and door interlock in ladder logic: a latch that restarts only when both guards are closed and a reset is given |
| `SimulatePlant`, `SimulateRobot`, `SimulateVision` | The simulated devices, with settable failure rates and fault injection in `SimControl` |
| Helper blocks | `ClassifyWeight`, the telegram functions (`ParseNumber`, `BuildReq`, `BuildRes`, `BuildLif`, `PadText`, `FormatSigned`), `FormatDigits`, `GenerateRandom`, `DebounceSignal`, `SimulatePosition`, `WriteFaultLog` |
| OB100, OB80, OB82, OB86, OB121 | Startup and the fault OBs. They only write to `FaultLog`, which keeps the CPU in RUN |

## Screenshots

Taken from the TIA Portal V21 project on 2026-12-01 and 2026-12-08. **They show the engineering project as compiled, not a running cell: nothing has been run.** The text sources in `src/` remain the reference; the pictures show how the blocks look in the editor, and show the one block that has no SCL source, the ladder block `GuardSafety`, whose export is [`src/guard_safety.xml`](src/guard_safety.xml).

**The ladder block `GuardSafety`**, four networks, as described in [`docs/guard_safety_lad.md`](docs/guard_safety_lad.md):

![GuardSafety in ladder logic: both guards closed, the latch set, the latch reset by a reset pulse, the output](docs/images/01_guard_safety_lad.png)

**The compile results**, taken with *Rebuild all* for the hardware and then for the software of the PLC. The hardware compile has no errors and one warning: the CPU display has no password protection, which does not matter for a project that is not downloaded to a real CPU. The software compile has no errors and no warnings, and includes the consistency check of the safety administration that TIA Portal generates for an F-CPU. The list is scrolled to its end, so only the last blocks are visible; the totals are in the line above the list.

![Hardware compile: errors 0, warnings 1 (CPU display without password protection)](docs/images/02a_compile_hardware.png)

![Software compile: errors 0, warnings 0, with the consistency check of the safety administration](docs/images/02b_compile_software.png)

**The project tree.** Left: the program blocks (organization blocks, functions, function blocks, data blocks). The three blocks at the bottom, `FOB_RTG1`, `Main_Safety_RTG1` and `Main_Safety_RTG1_DB`, are generated by TIA Portal for the F-CPU and are not part of this project's logic. Right: the tag tables and the user data types.

| <img src="docs/images/03a_project_tree_program_blocks.png" alt="Project tree: program blocks" width="320"> | <img src="docs/images/03b_project_tree_tags_and_types.png" alt="Project tree: PLC tags and PLC data types" width="320"> |
|---|---|

**The hardware:** a CPU 1516F-3 PN/DP and three standard modules, a digital input, a digital output and an analog input module, at the addresses of [`docs/io_list.md`](docs/io_list.md):

![Device view: CPU 1516F-3 PN/DP, DI 16, DQ 16, AI 4, firmware V4.1](docs/images/04_hardware_cpu.png)

**The two organization blocks that do the work:** OB1, the main cycle, calls `MapInputs`, `ControlCell` and `MapOutputs`; OB30, a cyclic interrupt of 10 ms (10000 microseconds), runs the three simulators.

![OB1 MainCycle](docs/images/05_ob1_main_cycle.png)

![OB30 PlantSimulation with its cyclic time of 10000 microseconds](docs/images/06_ob30_plant_simulation.png)

**`ControlCell` calls the other blocks in a fixed order:** `GuardSafety`, `ExecuteOrder`, then `RunPickCycle`, `HandleVision`, `HandleRobot` and the two `ControlPosition` instances (lines 65 to 112 and 103 to 164 of the block):

![ControlCell: the safe-stop latch and ExecuteOrder](docs/images/07a_control_cell_calls_1.png)

![ControlCell: the pick cycle, the vision link, the robot and the two positions](docs/images/07b_control_cell_calls_2.png)

**The cross-references of the 19 I/O tags** show that the control logic does not touch the physical inputs and outputs directly: the 7 inputs are read only in `MapInputs`, the 12 outputs are written only in `MapOutputs` (`docs/architecture.md`, section 3):

![Cross-reference list of the %I and %Q tags: each is used only by MapInputs or MapOutputs](docs/images/08_cross_reference_io.png)

## Trying it (not yet done)

These are the steps the design is built for. They have not been run.

1. Either retrieve the project archive in `project/` (**Project, Retrieve** in TIA Portal V21), or import the sources in the order of [`docs/build_order.md`](docs/build_order.md), create the OBs and `GuardSafety` as described there, and download to S7-PLCSIM, which the author could not do (the installation was not approved). Read the note under step 9 first: `src/control_cell.scl` is the final version, while the order in `build_order.md` was followed with an earlier version of it from the git history.
2. In a watch table, set `CellCmd.reqMode` to 1 (Auto), fill `CellCmd.newOrder` (order ID, quantity, and any product ID that is not empty, for example `P1`) and set `CellCmd.cmdAddOrder`.
3. Watch `CellStatus`: the order state, the pick-cycle state, the pause reason and the items picked. The state numbers are listed in `docs/io_list.md` section 8. If the cell does not move, `CellStatus` also shows the robot's state and fault code, whether the robot waits for a reset, the fault codes of the two tote positions and, for an order that was not taken, `orderRefused`. The counters are not in `CellStatus`: they are `InstControlCell.instExec.statPicks` and the others (`docs/architecture.md` section 7).
4. Provoke a failure from `SimControl`: `forceNextOutcome` for a missed grasp, a drop or a double pick; `visionExtraDelayMs` or `visionLinkEnabled` for vision faults; `injectRobotFault` for a robot fault; `simLightCurtainBroken` for the safe stop.

## Terms

| Term | Meaning |
|---|---|
| TIA Portal, S7-PLCSIM | Siemens' engineering software, and its simulator for S7 CPUs |
| OB, FB, FC, DB | Organization block (a program entry point called by the CPU, such as the main cycle OB1), function block (has its own memory), function (no memory), data block |
| Instance DB | The data block that holds the memory of one call of a function block |
| UDT | User data type: a named structure |
| SCL, LAD | Siemens' Structured Text and ladder logic, two of the IEC 61131-3 languages TIA Portal offers |
| `REQ`, `RES`, `LIF` | The three telegram types of the vision link: the request, the response and the heartbeat (`docs/interface_spec.md`) |
| `Program_Alarm` | The Siemens instruction that raises an alarm with associated values (not used in this build) |
| HMI | Human-machine interface: an operator screen (not part of this build) |
| WCS | Warehouse control system: the software above the cell that releases the orders |
| Tote | A container that moves on the conveyors |
| FR-nn, AT-nn, EX-01 | The requirements and acceptance tests, defined in [`docs/requirements.md`](docs/requirements.md) |
| Phase, batch | The stages of the build and its groups of files; see [`docs/build_order.md`](docs/build_order.md) |

## Where to read

| File | What it holds |
|---|---|
| [`docs/requirements.md`](docs/requirements.md) | What the controller must do: the functional requirements FR-01 to FR-09, the acceptance tests AT-01 to AT-08, and what this build leaves out |
| [`docs/architecture.md`](docs/architecture.md) | Layers, the simulation boundary, the blocks, the state machines, the design decisions |
| [`docs/interface_spec.md`](docs/interface_spec.md) | The telegrams and handshakes between the PLC, the robot and the vision system |
| [`docs/io_list.md`](docs/io_list.md) | Every signal, with address and direction |
| [`docs/build_order.md`](docs/build_order.md) | How the sources in `src/` go into a TIA Portal project, in the order that compiles |
| [`docs/ob_setup.md`](docs/ob_setup.md) | The organization blocks, which are created in TIA Portal rather than imported |
| [`docs/guard_safety_lad.md`](docs/guard_safety_lad.md) | The safe-stop block, built by hand in ladder logic: the networks and how it is checked |
| [`docs/images/`](docs/images/) | Screenshots of the TIA Portal project, shown in the README above |
| [`project/`](project/) | The TIA Portal project archive (`.zap21`), compiled on 2026-12-08, never run |

## Repository layout

- `src/` holds the block sources as text: UDTs (`.udt`), data blocks (`.db`) and SCL blocks (`.scl`), plus the PLC tag list (`plc_tags.tsv`), which is pasted into a TIA tag table. Import the block sources with **External source files**, **Generate blocks from source**. `organization_blocks.scl` is the text of the seven organization blocks for reference: they are created in TIA Portal and the code is pasted in, not imported (`docs/ob_setup.md`). The one ladder-logic block, `GuardSafety`, has no SCL source: `guard_safety.xml` is its export from TIA Portal (SIMATIC ML, written through a Version Control Interface workspace on 2026-12-08), and `docs/guard_safety_lad.md` describes it. The XML has not been imported back into a project to test the round trip.
- `project/` holds the TIA Portal project archive (`.zap21`).
- `docs/` holds the design documents.

The TIA Portal project itself is binary and cannot be compared line by line, so the text sources in `src/` are the reference for reading and reviewing the code. The project archive is in `project/` (`S7_PickingCell_20261208_1814.zap21`, TIA Portal V21): the whole project as compiled on 2026-12-08, including the hardware configuration and the ladder block. Open it in TIA Portal V21 with **Project, Retrieve**. It has been compiled but never run.

## Requirements

- TIA Portal V21, STEP 7 Professional
- A CPU 1516F-3 PN/DP in the project (6ES7 516-3FP03-0AB0); the program uses no F-specific function
- S7-PLCSIM V21 to run it (not used: the installation was not approved)

## License

MIT, see [`LICENSE`](LICENSE).
