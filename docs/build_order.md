# Build order

How the block sources in `src/` go into a TIA Portal project, in the order that compiles. The TIA project itself (`.ap21`) is not in this repository; the sources are.

## 1. The TIA Portal project

| Item | Setting |
|---|---|
| Project name | `S7_PickingCell`, stored outside the repository |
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

Steps 17 onward (the vision simulator) are added as they are written.

## 3. After each import

- Compile hardware and software; the result must show no errors.
- Check that the block opens and that comments and the **optimized block access** attribute survived the import.
- Export the blocks back to `src/` once they are stable (**Generate source from blocks**), so the repository holds what the project holds. TIA writes one file per category (all UDTs in one `.udt`, all DBs in one `.db`, all FBs and FCs in one `.scl`), not one file per source. Export to a scratch folder and compare block by block with `src/`; do not overwrite `src/`.
- Do not click the `IF`, `CASE`, `FOR` or `WHILE` buttons above the SCL editor unless you mean to: they paste an empty template at the cursor, which then fails the compile with `Invalid character '_counter_'`.

The first round trip (2026-11-23, 21 blocks) matched `src/` apart from whitespace, digit separators (`1_103_515_245`) and the quotes TIA puts around a called block's name (`"FormatDigits"(...)`).
