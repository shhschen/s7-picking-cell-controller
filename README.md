# s7-picking-cell-controller

An S7-1500 **cell controller for a goods-to-person robotic piece-picking station**, written in SCL for TIA Portal V21. It brings source and order totes in and out, asks a vision system where to pick, tells a robot to execute the pick, checks the result on a scale, and is meant to recover on its own from the ways picking fails.

Everything is designed to run in simulation, with no hardware. The robot, the vision system, the conveyors, the clamps and the scale are simulated by blocks in the project. They answer through the same signals and telegrams a real device would use, so the control logic does not know it is talking to a simulation.

## Status

Work in progress. Be aware of what is and is not done:

- **Done, and compiling in TIA Portal V21 for a CPU 1516F-3 PN/DP (an F-CPU, used without a safety program of its own):** the interface design, the data types and data blocks, the simulated plant, robot and vision system, the input/output mapping, the telegram handling of the vision link, the robot handshake, one pick cycle with its vacuum and weight checks, order execution with the recovery rules for a missed grasp, a dropped item, a double pick, an empty tote and vision or robot faults, the safe-stop latch (written in ladder logic), the fault log and the organization blocks.
- **Not done: nothing has been run yet.** S7-PLCSIM is not installed, so no behavior has been verified beyond the compiler. Every statement about how the cell behaves describes the design, not an observed run.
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

## Trying it (not yet done)

These are the steps the design is built for. They have not been run.

1. Import the sources in the order of [`docs/build_order.md`](docs/build_order.md), create the OBs and `GuardSafety` as described there, and download to S7-PLCSIM. Read the note under step 9 first: `src/control_cell.scl` is the final version, while the order in `build_order.md` was followed with an earlier version of it from the git history.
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

## Repository layout

- `src/` holds the block sources as text: UDTs (`.udt`), data blocks (`.db`) and SCL blocks (`.scl`), plus the PLC tag list (`plc_tags.tsv`), which is pasted into a TIA tag table. Import the block sources with **External source files**, **Generate blocks from source**. `organization_blocks.scl` is the text of the seven organization blocks for reference: they are created in TIA Portal and the code is pasted in, not imported (`docs/ob_setup.md`). The one ladder-logic block, `GuardSafety`, cannot be written as source text; `docs/guard_safety_lad.md` describes it, and no export of the block is in the repository.
- `docs/` holds the design documents.

The TIA Portal project itself is binary and cannot be compared line by line, so the text sources in `src/` are the reference for reading and reviewing the code. The finished project will be added to this repository as a TIA Portal archive (`.zap21`) once it has been run in S7-PLCSIM; until then the repository holds the sources and documents only.

## Requirements

- TIA Portal V21, STEP 7 Professional
- A CPU 1516F-3 PN/DP in the project (6ES7 516-3FP03-0AB0); the program uses no F-specific function
- S7-PLCSIM V21 to run it (not yet used)

## License

MIT, see [`LICENSE`](LICENSE).
