# Build order

How the block sources in `src/` go into a TIA Portal project, in the order that compiles. The sources are in this repository. The project has been compiled but never run (the installation of S7-PLCSIM was not approved), and the project archive (`.zap21`, 2026-12-08) is in `project/`, next to the sources.

## Phases and what each delivered

The work was planned in nine phases, 0 to 8. The plan itself is not part of this repository, so this table is its record. A **batch** is a group of source files written, imported and compiled together, named after its phase and a letter (3c, 4a, 5b and so on). The numbers are those of the headings below and of [`architecture.md`](architecture.md) section 16. Nothing has been run yet, because S7-PLCSIM is not installed: "done" means written and compiled in TIA Portal.

| Phase | What it delivered | Where |
|---|---|---|
| 0 Set-up | The decisions: TIA Portal V21, the repository name and where it is hosted | `architecture.md` section 1 |
| 1 Connectivity spike | A small TCP test project, kept outside this repository. Its result: the vision simulator runs as an FB inside the PLC instead of as an external program (decided 2026-11-21) | `architecture.md` section 14, item 9 |
| 2 Design | The architecture, the interface spec and the I/O list; reviewed and accepted 2026-11-21 | `architecture.md`, `interface_spec.md`, `io_list.md`, and the requirements in `requirements.md` |
| 3 Foundation | The data types, the global DBs, the tag table, the I/O mapping with `SIM_ENABLE`, the tote positions and the first `ControlCell`, the seven OBs, `FaultLog` and `WriteFaultLog`, and the plant and robot simulators in OB30 | Steps 1 to 16 (batches 3c to 3f; steps 1 to 7 come before them), `ob_setup.md` |
| 4 Vision link | The `VisionLink` DB, the telegram helpers (`REQ`, `RES`, `LIF`), the vision simulator and `HandleVision`: sequence check, 1 s timeout, heartbeat and link status | Steps 17 to 23 (batches 4a and 4b), `interface_spec.md` |
| 5 Pick cycle and order | `HandleRobot` with the four-way handshake, `ClassifyWeight`, `RunPickCycle`, `ExecuteOrder`, and `ControlCell` wired to all of them. Recovery from a missed grasp, a dropped item, a double pick and an empty source tote; the four modes | Steps 24 to 28 (batches 5a and 5b), `architecture.md` section 7 |
| 6 Safe stop | `GuardSafety` in LAD, built by hand: a latch that stops the cell when the light curtain or the door opens and restarts only after both are closed and a reset | Steps 29 and 30 (batch 6a), `guard_safety_lad.md` |
| 7 Tests | Not started, and not possible: the tests need S7-PLCSIM, whose installation was not approved. Reduced to one demonstration run (`architecture.md` section 16) | |
| 8 Finish | Partly done: the `.zap21` archive is in `project/`. Not done: the demo script and the recording, which need a run | |

The scope reduction of 2026-11-27 (`architecture.md` section 16) dropped the order queue, the product table, the warehouse and vision logs, the metrics, the alarms and the 30-minute test. Recovery from failed picks (FR-03 to FR-06 of [`requirements.md`](requirements.md)), the robot part of FR-07 and the modes (FR-09) therefore came with Phase 5, the vision part of FR-07 with Phase 4, and the safe stop is Phase 6. The metrics and alarms were not built.

## 1. The TIA Portal project

| Item | Setting |
|---|---|
| Project name | `S7_PickingCell`, stored outside the repository while it was built; the archive of the compiled project is in `project/` |
| CPU | CPU 1516F-3 PN/DP, 6ES7 516-3FP03-0AB0, firmware V4.1. An F-CPU: the project uses the F variant, but the program does not need it (`architecture.md` section 1). TIA Portal adds the safety administration, an F-runtime group and the blocks `FOB_RTG1`, `Main_Safety_RTG1` and `Main_Safety_RTG1_DB` by itself; leave them as generated |
| Central modules | As built: a digital input module `DI 16x24VDC BA` (6ES7 521-1BH10-0AA0, slot 2), a digital output module `DQ 16x24VDC/0.5A BA` (6ES7 522-1BH10-0AA0, slot 3) and an analog input module `AI 4xU/I/RTD/TC ST` (6ES7 531-7QD00-0AB0, slot 4), all standard modules. Make sure the digital input and output start addresses are 0 and set the **analog input start address to 64**, so the addresses are those of [`io_list.md`](io_list.md): `%I0.0` to `%I0.5`, `%Q0.0` to `%Q1.3` and the scale channel `%IW64` |
| Access control | CPU properties, **Protection & Security**, **Access control**: choose **Disable access control**. The project runs only on S7-PLCSIM. With the default (access control enabled, no user with the Full access right) the hardware compile fails with "At least one user must have the following runtime right: Full access". A real CPU would keep access control on |
| Global constants | In the PLC tag table `TagsConfig`: `SIM_ENABLE` (`Bool`, `TRUE`), `OB30_INTERVAL_MS` (`Int`, `10`). More are added as the blocks that need them arrive |

## 2. Import order

Each source file is added under **External source files**, then **Generate blocks from source**, then compiled before the next one is imported. Files are listed in dependency order.

| Step | File | Generates |
|---|---|---|
| 1 | `src/types_cell.udt` | `typeCellInputs`, `typeCellOutputs`, `typeCellCommand`, `typeCellStatus` |
| 2 | `src/types_robot.udt` | `typeRobotPose`, `typeToRobot`, `typeFromRobot`, `typeRobotInterface` |
| 3 | `src/types_sim.udt` | `typeSimInputs`, `typeSimControl` |
| 4 | `src/dbs_cell.db` | `CellIn`, `CellOut`, `CellCmd`, `CellStatus` |
| 5 | `src/dbs_robot_sim.db` | `RobotIf`, `SimInputs`, `SimControl` |
| 6 | `src/sim_helpers.scl` | `GenerateRandom`, `FormatDigits` |
| 7 | `src/sim_plant.scl` | `SimulatePosition`, `SimulatePlant` |

### I/O mapping (batch 3c)

Before step 8, create the PLC tags the mapping blocks refer to.

- **Tag table `TagsConfig`, tab "User constants":** `SIM_ENABLE` (`Bool`, `TRUE`) and `OB30_INTERVAL_MS` (`Int`, `10`), as in section 1.
- **A tag table for the field I/O** (the default tag table is fine): the 19 tags of `src/plc_tags.tsv` (name, data type, address, comment). Open the file in Excel or a text editor, copy the data rows without the header, click the first empty **Name** cell of the tag table and paste. If the paste does not take, type them in; they are 6 inputs, 12 outputs and `scaleRaw`.
- The names must match exactly, because `MapInputs` and `MapOutputs` refer to them by name. If the I/O modules already created tags for the same addresses, TIA shows a warning about duplicate addresses; delete the module's own tags or keep only one name per address.

| Step | File | Generates |
|---|---|---|
| 8 | `src/io_map.scl` | `DebounceSignal`, `MapInputs`, `MapOutputs` |

### Tote positions and the supervisor (batch 3d)

| Step | File | Generates |
|---|---|---|
| 9 | `src/control_cell.scl` | `ControlPosition`, `ControlCell` |

Nothing calls these two until the OBs of batch 3e exist.

**The file in the repository is the final version.** `src/control_cell.scl` was written again in batches 5b and 6a (steps 28 and 30), and the repository holds only the last text. That text declares instances of `HandleVision`, `HandleRobot`, `RunPickCycle`, `ExecuteOrder` and `GuardSafety`, which do not exist at step 9, so step 9 fails with it. To follow the steps in this order, take the file as it was at step 9 from the git history: `git show e987e5b:src/control_cell.scl`. To build from the final sources instead, import `control_cell.scl` only after `GuardSafety` exists (step 29), and create the instance DB `InstControlCell` and the OBs after it. That second route has not been tried.

### OBs, logs and instance DBs (batch 3e)

| Step | File | Generates |
|---|---|---|
| 10 | `src/types_log.udt` | `typeFaultRecord`, `typeFaultLog` |
| 11 | `src/dbs_runtime.db` | `FaultLog` and the instance DBs `InstMapInputs`, `InstControlCell`, `InstSimulatePlant` |
| 12 | `src/log_helpers.scl` | `WriteFaultLog` |
| 13 | the seven OBs | created in TIA and pasted, **not imported**: see [`ob_setup.md`](ob_setup.md) |

Step 11 needs the three FBs of steps 7 to 9 to exist, because each instance DB is typed with its FB's name. If the import of an instance DB fails, create it in TIA instead: **Add new block**, **Data block**, type `MapInputs` (and so on), with the name above.

### Robot simulator (batch 3f)

| Step | File | Generates |
|---|---|---|
| 14 | `src/sim_robot.scl` | `SimulateRobot` |
| 15 | `src/dbs_inst_robot.db` | the instance DB `InstSimulateRobot` |
| 16 | OB30 | add the line `"InstSimulateRobot"(tickMs := "OB30_INTERVAL_MS");` below the plant line, see [`ob_setup.md`](ob_setup.md) |

The instance DB has its own file, not an addition to `dbs_runtime.db`, so that the files already imported do not change. If its import fails, create it in TIA as in batch 3e. Step 16 is typed into the existing OB30, not imported.

### Vision link (batch 4a, Phase 4)

| Step | File | Generates |
|---|---|---|
| 17 | `src/types_vision.udt` | `typeTelegramChannel`, `typeVisionLink` |
| 18 | `src/dbs_vision.db` | `VisionLink` |
| 19 | `src/telegram_helpers.scl` | `PadText`, `FormatSigned`, `ParseNumber`, `BuildReq`, `BuildLif`, `BuildRes` |

Nothing calls these yet.

### Vision simulator and PLC side (batch 4b, Phase 4)

| Step | File | Generates |
|---|---|---|
| 20 | `src/sim_vision.scl` | `SimulateVision` |
| 21 | `src/dbs_inst_vision.db` | the instance DB `InstSimulateVision` |
| 22 | OB30 | add the line `"InstSimulateVision"(tickMs := "OB30_INTERVAL_MS");` below the robot line, see [`ob_setup.md`](ob_setup.md) |
| 23 | `src/handle_vision.scl` | `HandleVision` |

`HandleVision` is called from `ControlCell` (batch 5b), as a multi-instance, so it has no instance DB of its own. Until then it only compiles; nothing runs it.

### Robot handshake and pick cycle (batch 5a, Phase 5)

| Step | File | Generates |
|---|---|---|
| 24 | `src/handle_robot.scl` | `HandleRobot` |
| 25 | `src/classify_weight.scl` | `ClassifyWeight` |
| 26 | `src/run_pick_cycle.scl` | `RunPickCycle` (calls `ClassifyWeight`, so import step 25 first) |

None of the three has an instance DB: `ControlCell` calls them as multi-instances (batch 5b). Until then they only compile.

### Order execution and the supervisor (batch 5b, Phase 5)

| Step | File | Generates |
|---|---|---|
| 27 | `src/execute_order.scl` | `ExecuteOrder` |
| 28 | `src/control_cell.scl` | `ControlPosition` (unchanged) and `ControlCell` (replaced: it now calls `HandleVision`, `HandleRobot`, `RunPickCycle`, `ExecuteOrder`) |

Step 28 re-imports a file that was imported before: let TIA **overwrite** both blocks. `ControlCell` has new multi-instances, so its instance DB `InstControlCell` must be updated; the compile normally does it. If it reports the DB as inconsistent, delete `InstControlCell`, create it again (**Add new block**, **Data block**, type `ControlCell`, name `InstControlCell`), and compile. The OB1 call does not change.

### Safe stop (batch 6a, Phase 6)

| Step | What | Result |
|---|---|---|
| 29 | Create `GuardSafety` in TIA Portal, language **LAD**, and build its four networks by hand | the FB `GuardSafety`; see [`guard_safety_lad.md`](guard_safety_lad.md) |
| 30 | Import `src/control_cell.scl` again, overwriting | `ControlCell` calls `GuardSafety` |

Step 29 is not an import: a LAD block cannot be written as source text (its export is `src/guard_safety.xml`). Step 30 needs the block to exist, so do 29 first. Step 30 changes the interface of `ControlCell` again (one more multi-instance), so the notes on `InstControlCell` under batch 5b apply here too.

### Changes after the first build (2026-11-30)

Five source files changed after step 30: `types_cell.udt` (`typeCellStatus` has six new members), `execute_order.scl` (a new output, `refuseCode`), `handle_robot.scl`, `control_cell.scl` (`ControlPosition` and `ControlCell`) and `io_map.scl` (a comment only, no need to import it again). In a project built from the earlier files, import the first four again, overwriting, in this order, and compile after each: `types_cell.udt`, `execute_order.scl`, `handle_robot.scl`, `control_cell.scl`. The DB `CellStatus` and the instance DB `InstControlCell` follow their types when the project is compiled; if TIA reports one of them as inconsistent, see the notes under batch 5b.

### Building from the final sources (not tried)

The steps above are the order in which the project was built. They cannot be followed with the files of this repository alone, because `control_cell.scl` is the final version (see the note under step 9). A route that uses only these files, and so skips steps 9 and 28, would be the following. **It has not been tried.**

1. Steps 1 to 8: the types, the DBs, the helpers, the plant, the I/O mapping, as above.
2. Step 10 (`types_log.udt`), steps 14 and 15 (the robot simulator), steps 17 to 21 (the vision link and the vision simulator) and step 23 (`HandleVision`).
3. Steps 24 to 27: `HandleRobot`, `ClassifyWeight`, `RunPickCycle`, `ExecuteOrder`.
4. Step 29: `GuardSafety`, by hand.
5. Step 30: `control_cell.scl`, once.
6. Step 11 (`dbs_runtime.db`, which needs `ControlCell`), step 12 (`WriteFaultLog`, which needs `FaultLog`) and step 13 (the OBs, with all three lines of OB30, because the instance DBs of steps 15 and 21 exist by now).

Compile after every import.

## 3. After each import

- Compile hardware and software; the result must show no errors.
- Check that the block opens and that comments and the **optimized block access** attribute survived the import.
- Export the blocks back to `src/` once they are stable (**Generate source from blocks**), so the repository holds what the project holds. TIA writes one file per category (all UDTs in one `.udt`, all DBs in one `.db`, all FBs and FCs in one `.scl`), not one file per source. Export to a scratch folder and compare block by block with `src/`; do not overwrite `src/`.
- SCL reserves some words that look harmless. `counter` as a parameter name fails with `The specified value "counter" is invalid` (found in batch 4a; the parameter of `BuildLif` is now `lifNumber`). If a name is rejected for no visible reason, rename it.
- Do not click the `IF`, `CASE`, `FOR` or `WHILE` buttons above the SCL editor unless you mean to: they paste an empty template at the cursor, which then fails the compile with `Invalid character '_counter_'`.

The first round trip (2026-11-23, 21 blocks) matched `src/` apart from whitespace, digit separators (`1_103_515_245`) and the quotes TIA puts around a called block's name (`"FormatDigits"(...)`).
