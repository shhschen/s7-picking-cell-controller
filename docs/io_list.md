# I/O list

> **Status: the Phase 2 design (reviewed 2026-11-21), kept up to date for the build.** Every signal of the cell controller, with its tag name and meaning. The addresses are those of the rack configured in Phase 3 (`src/plc_tags.tsv`). Tag names follow Siemens' style guide: `lowerCamelCase`, Booleans read as `is…`, commanded actuators start with `cmd`. All of these go through the tag table with comments, and the control logic uses no absolute address.

## 1. Field I/O (central modules)

The rack carries one digital input, one digital output and one analog input module. Only `MapInputs` and `MapOutputs` reference these tags. With `SIM_ENABLE` = `TRUE`, `SimulatePlant` writes the same values into `SimInputs` instead.

### Digital inputs

| Address | Tag | Meaning |
|---|---|---|
| `%I0.0` | `isSrcTotePresent` | Photo-eye at the source position, `TRUE` = a tote is there |
| `%I0.1` | `isSrcClamped` | Source clamp sensor, `TRUE` = clamped |
| `%I0.2` | `isOrdTotePresent` | Photo-eye at the order position |
| `%I0.3` | `isOrdClamped` | Order clamp sensor |
| `%I0.4` | `isLightCurtainClear` | Light curtain, `TRUE` = beam unbroken. Normally closed, so a broken wire reads `FALSE` |
| `%I0.5` | `isDoorClosed` | Door switch chain, `TRUE` = door closed. Normally closed |

### Digital outputs

| Address | Tag | Meaning |
|---|---|---|
| `%Q0.0` | `cmdSrcInConveyor` | Run the source in-feed conveyor |
| `%Q0.1` | `cmdSrcOutConveyor` | Run the source out-feed conveyor |
| `%Q0.2` | `cmdSrcStop` | Extend the stop at the source position |
| `%Q0.3` | `cmdSrcClamp` | Close the source clamp |
| `%Q0.4` | `cmdOrdInConveyor` | Run the order in-feed conveyor |
| `%Q0.5` | `cmdOrdOutConveyor` | Run the order out-feed conveyor |
| `%Q0.6` | `cmdOrdStop` | Extend the stop at the order position |
| `%Q0.7` | `cmdOrdClamp` | Close the order clamp |
| `%Q1.0` | `cmdSrcToteRequest` | Ask the upstream system for a source tote |
| `%Q1.1` | `cmdOrdToteRequest` | Ask the upstream system for an order tote |
| `%Q1.2` | `cmdLampManualCheck` | Lamp: the order tote is flagged for manual check |
| `%Q1.3` | `cmdBeaconFault` | Beacon: a fault or a safe stop is active |

### Analog input

| Address | Tag | Meaning |
|---|---|---|
| `%IW64` | `scaleRaw` | Order-tote scale, normalized `0` to `27648` for `0` to `20000` g. `MapInputs` converts it to grams (`CellIn.scaleGrams`, `DInt`) and filters it |

## 2. Identification data (simulated only)

| Where | Tag | Meaning |
|---|---|---|
| `SimInputs`, then `CellIn` | `srcToteId`, `ordToteId` (`String[10]`) | The IDs a barcode reader would deliver when a tote arrives. Not field I/O; always simulated |

## 3. Robot interface (`RobotIf`)

Handshake and timing are in [`interface_spec.md`](interface_spec.md) section 7. Members:

| Direction | Member | Type |
|---|---|---|
| PLC to robot | `toRobot.enable`, `reset`, `pickRequest`, `placeRequest`, `abort` | Bool |
| PLC to robot | `toRobot.pickPose.x`, `.y`, `.z` (mm), `.rotation` (0.1°) | Int |
| Robot to PLC | `fromRobot.ready`, `fault`, `pickAck`, `pickDone`, `gripperVacuumOk`, `placeDone`, `inHome` | Bool |
| Robot to PLC | `fromRobot.faultCode` | Int |

## 4. Vision link (`VisionLink`)

Telegram formats are in [`interface_spec.md`](interface_spec.md) sections 3 to 5, transport in section 8.

| Member | Type | Meaning |
|---|---|---|
| `toVision`, `fromVision` | `typeTelegramChannel` | One slot per direction: `text` (`String[48]`), `sentCount` and `readCount` (`DInt`) |
| `lastSent`, `lastReceived` | `String[48]` | The last telegram sent and the last one taken in, for the watch table |
| `malformedTelegrams`, `staleTelegrams`, `visionTimeouts` | `DInt` | Counters (`interface_spec.md` section 6) |
| `linkUp` | Bool | The heartbeat was seen within the last 3 s |

## 5. Operator commands (`CellCmd`)

Written from a watch table. The HMI is a stretch goal.

| Member | Type | Meaning |
|---|---|---|
| `reqMode` | `Int` | `0` Stop, `1` Auto, `2` Step, `3` Manual |
| `cmdStep` | Bool | In Step mode, run one pick cycle. Set to `TRUE`; the logic clears it |
| `cmdReset` | Bool | Reset a safe stop, a robot fault or a tote-position fault. Set to `TRUE`; the logic clears it at the end of the scan, so it is a one-scan pulse that each block takes only in the state where it waits for a reset (architecture section 7) |
| `cmdClearMetrics` | Bool | Zero the metrics. **Not used:** metrics are not built (architecture section 16); the member is still in the UDT |
| `cmdAddOrder` | Bool | Take `newOrder` when the cell is free (there is no queue). The logic clears it once the order is taken or refused; `CellStatus.orderRefused` says why |
| `newOrder.orderId`, `.quantity` | `DInt`, `Int` | The order to add |
| `newOrder.productId` | `String[12]` | Any ID that is not empty. There is no `Products` table in this build: every item weighs 250 g (a constant of `ControlCell`) |
| `manSrcInConveyor`, `manSrcOutConveyor`, `manSrcStop`, `manSrcClamp`, `manOrdInConveyor`, `manOrdOutConveyor`, `manOrdStop`, `manOrdClamp` | Bool | Manual-mode requests for the matching outputs, subject to the interlocks |
| `manSrcToteRequest`, `manOrdToteRequest` | Bool | Manual-mode tote requests (added in Phase 3, so a tote can be brought in without an order) |

In Auto and Step the `man…` bits are ignored: `ExecuteOrder` (batch 5b) drives the two tote positions. Before it existed they were read there as requests; that placeholder is gone.

## 6. Simulation control (`SimControl`)

Written from a watch table to provoke the failures of the acceptance tests. Defaults are what `requirements.md` gives, or this draft's proposal where marked.

| Member | Type | Default | Meaning |
|---|---|---|---|
| `missRatePct` | `Int` | 4 | Missed grasp |
| `dropRatePct` | `Int` | 2 | Dropped item |
| `doublePickRatePct` | `Int` | 2 | Double pick. Success is the remainder, 92% |
| `forceNextOutcome` | `Int` | 0 | `0` none, `1` miss, `2` drop, `3` double. Used once, then cleared |
| `robotCycleTimeMs` | `Int` | 2500 | One pick-and-place cycle |
| `injectRobotFault` | `Int` | 0 | A fault code (101 to 103). The robot simulator raises it, then clears the member |
| `visionMinMs`, `visionMaxMs` | `Int` | 150, 600 | Reply time range |
| `visionExtraDelayMs` | `Int` | 0 | Added to every reply (AT-04 uses 2000) |
| `visionLinkEnabled` | Bool | `TRUE` | `FALSE` cuts the link (AT-05) |
| `visionNoCandidateRatePct` | `Int` | 0 (proposed) | No candidate although items remain |
| `visionLowScoreRatePct` | `Int` | 0 (proposed) | Candidates scored 20 to 59 |
| `sourceToteItems` | `Int` | 50 (proposed) | Items on the next source tote (AT-03 uses 6) |
| `sourceItemWeightG` | `Int` | 250 (proposed) | Unit weight of the items on the next source tote; matches the constant `UNIT_WEIGHT_G` of `ControlCell`. The scale rises by this much per item placed |
| `toteArrivalMs` | `Int` | 3000 | Time from a tote request to its arrival |
| `scaleNoiseG` | `Int` | 2 | Scale noise, ± grams |
| `simLightCurtainBroken`, `simDoorOpen` | Bool | `FALSE` | Break a guard (AT-07) |
| `randomSeed` | `DInt` | fixed | Seed for the random generator, so runs repeat. It is read on the first call after a restart only: changing it while the CPU runs has no effect |

## 7. Simulation state (`SimInputs`, not mapped into `CellIn`)

| Member | Type | Meaning |
|---|---|---|
| `sourceItemsLeft` | `Int` | Items remaining in the source tote at the position |
| `sourceItemWeightG` | `Int` | Unit weight of those items, copied from `SimControl` when the tote arrives |
| `orderToteWeightG` | `DInt` | True weight on the order scale, before noise |

## 8. Status for the operator (`CellStatus`)

| Member | Type | Meaning |
|---|---|---|
| `mode` | `Int` | The mode in effect |
| `orderState`, `pickCycleState`, `srcPositionState`, `ordPositionState` | `Int` | Current state constants of the order, the pick cycle and the two tote positions |
| `pauseReason` | `Int` | `0` none, `1` starved, `2` vision, `3` robot, `4` safety |
| `activeOrderId` | `DInt` | The order being executed |
| `itemsPicked` | `Int` | Items confirmed so far for it |
| `lastResult` | `Int` | The last pick-cycle result code |
| `orderRefused` | `Int` | Why the last order command was refused: `0` none, `1` quantity outside 1 to 999, `2` product ID empty (the quantity is tested first). Cleared when an order is taken |
| `robotState` | `Int` | Handshake state of `HandleRobot` (values below) |
| `robotNeedsReset` | Bool | The handshake waits for `cmdReset` (`HS_WAIT_RESET`): the robot is home, or an abort or a reset timed out |
| `robotFaultCode` | `Int` | 101 to 103 from the robot, 200 plus the step number for a handshake timeout, `0` if none |
| `srcFaultCode`, `ordFaultCode` | `Int` | Fault code of a tote position, `0` if none (codes in `architecture.md` section 7) |

The state members hold the numbers of the named constants in the blocks (`VAR CONSTANT`). The tables below copy them (checked 2026-11-30); the result codes are in `architecture.md` section 7.

| Member | Values |
|---|---|
| `mode` | 0 Stop, 1 Auto, 2 Step, 3 Manual |
| `orderState` | 0 `EO_IDLE`, 10 `EO_GET_TOTES`, 20 `EO_PICKING`, 30 `EO_RELEASE_SOURCE`, 40 `EO_FINISH`, 45 `EO_FLAGGED_FINISH` |
| `pickCycleState` | 0 `PC_IDLE`, 10 `PC_REQUEST_VISION`, 20 `PC_WAIT_VISION`, 30 `PC_SEND_PICK`, 40 `PC_WAIT_PICK`, 50 `PC_SEND_PLACE`, 60 `PC_WAIT_PLACE`, 70 `PC_SETTLE`, 90 `PC_DONE` |
| `srcPositionState`, `ordPositionState` | 0 `POS_EMPTY`, 10 `POS_REQUESTED`, 20 `POS_ARRIVING`, 30 `POS_AT_STOP`, 40 `POS_CLAMPING`, 50 `POS_CLAMPED`, 60 `POS_RELEASING`, 70 `POS_LEAVING`, 80 `POS_MANUAL`, 90 `POS_FAULT` |
| `robotState` | 0 `HS_DISABLED`, 10 `HS_WAIT_READY`, 20 `HS_IDLE`, 30 `HS_PICK_REQ`, 40 `HS_WAIT_PICKDONE`, 50 `HS_PICKED`, 60 `HS_PLACE_REQ`, 65 `HS_PLACE_DROP`, 70 `HS_ABORTING`, 80 `HS_WAIT_RESET`, 90 `HS_RESETTING` |
