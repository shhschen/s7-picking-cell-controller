# Build order

How the block sources in `src/` go into a TIA Portal project, in the order that compiles. The sources are in this repository. The finished TIA project is added as a `.zap21` archive after it has been run in S7-PLCSIM; until then only the sources are here.

## Phases and what each delivered

The plan has nine phases, 0 to 8, set in the hand-off brief. The build followed it with one change: the vision link was built before the pick cycle, so from Phase 4 on the numbers of this repository differ from those of the brief. The table uses this repository's numbers (the ones in the headings below and in [`architecture.md`](architecture.md) section 16); the last column gives the brief's. Nothing has been run yet, because S7-PLCSIM is not installed: "done" means written and compiled in TIA Portal.

| Phase | What it delivered | Where | Brief's phase |
|---|---|---|---|
| 0 Set-up | The decisions: TIA Portal V21, the repository name, where the account is | `architecture.md` section 1 | 0 |
| 1 Connectivity spike | A small TCP test project, kept outside this repository. Its result: the vision simulator runs as an FB inside the PLC instead of as an external program (decided 2026-11-21) | `architecture.md` section 14, item 9 | 1 |
| 2 Design | The architecture, the interface spec and the I/O list; reviewed and accepted 2026-11-21 | `architecture.md`, `interface_spec.md`, `io_list.md` | 2 |
| 3 Foundation | The data types, the global DBs, the tag table, the I/O mapping with `SIM_ENABLE`, the tote positions and the first `ControlCell`, the seven OBs, `FaultLog` and `WriteFaultLog`, and the plant and robot simulators in OB30 | Steps 1 to 16 (batches 3c to 3f; steps 1 to 7 come before them), `ob_setup.md` | 3 |
| 4 Vision link | The `VisionLink` DB, the telegram helpers (`REQ`, `RES`, `LIF`), the vision simulator and `HandleVision`: sequence check, 1 s timeout, heartbeat and link status | Steps 17 to 23 (batches 4a and 4b), `interface_spec.md` | 5 |
| 5 Pick cycle and order | `HandleRobot` with the four-way handshake, `ClassifyWeight`, `RunPickCycle`, `ExecuteOrder`, and `ControlCell` wired to all of them. Recovery from a missed grasp, a dropped item, a double pick and an empty source tote; the four modes | Steps 24 to 28 (batches 5a and 5b), `architecture.md` section 7 | 4, and most of 6 |
| 6 Safe stop | `GuardSafety` in LAD, built by hand: a latch that stops the cell when the light curtain or the door opens and restarts only after both are closed and a reset | Steps 29 and 30 (batch 6a), `guard_safety_lad.md` | the safety part of 6 |
| 7 Tests | Not started. The tests need S7-PLCSIM. Reduced to one demonstration run (`architecture.md` section 16) | | 7 |
| 8 Finish | Not started: the demo script, the recording and the `.zap21` archive | | 8 |

The scope reduction of 2026-11-27 (`architecture.md` section 16) dropped the order queue, the product table, the warehouse and vision logs, the metrics, the alarms and the 30-minute test. The brief's Phase 6 therefore split in two: its recovery cases and modes came with Phase 5 here, its safe stop is Phase 6, and its metrics and alarms were not built.

## 1. The TIA Portal project

| Item | Setting |
|---|---|
| Project name | `S7_PickingCell`, stored outside the repository while it is built; the finished project is archived into it (see above) |
| CPU | CPU 1516-3 PN/DP, 6ES7 516-3AP03-0AB0, firmware V4.1 |
| Central modules | One digital input module (16 channels, 24 V DC), one digital output module (16 channels, 24 V DC), one analog input module (8 channels, voltage/current). Set the **analog input start address to 64**, so the scale channel is `%IW64` as in [`io_list.md`](io_list.md) |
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

Step 29 is not an import: a LAD block cannot be written as source text. Step 30 needs the block to exist, so do 29 first. Step 30 changes the interface of `ControlCell` again (one more multi-instance), so the notes on `InstControlCell` under batch 5b apply here too.

## 3. After each import

- Compile hardware and software; the result must show no errors.
- Check that the block opens and that comments and the **optimized block access** attribute survived the import.
- Export the blocks back to `src/` once they are stable (**Generate source from blocks**), so the repository holds what the project holds. TIA writes one file per category (all UDTs in one `.udt`, all DBs in one `.db`, all FBs and FCs in one `.scl`), not one file per source. Export to a scratch folder and compare block by block with `src/`; do not overwrite `src/`.
- SCL reserves some words that look harmless. `counter` as a parameter name fails with `The specified value "counter" is invalid` (found in batch 4a; the parameter of `BuildLif` is now `lifNumber`). If a name is rejected for no visible reason, rename it.
- Do not click the `IF`, `CASE`, `FOR` or `WHILE` buttons above the SCL editor unless you mean to: they paste an empty template at the cursor, which then fails the compile with `Invalid character '_counter_'`.

The first round trip (2026-11-23, 21 blocks) matched `src/` apart from whitespace, digit separators (`1_103_515_245`) and the quotes TIA puts around a called block's name (`"FormatDigits"(...)`).
