# I/O list

> **Status: Phase 2 design, reviewed 2026-11-21.** Every signal of the cell controller, with its tag name and meaning. Addresses are proposals; they are fixed in Phase 3 when the rack is configured. Tag names follow Siemens' style guide: `lowerCamelCase`, Booleans read as `is…`, commanded actuators start with `cmd`. All of these go through the tag table with comments, and the control logic uses no absolute address.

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
| `toVision.slots`, `head`, `tail` | `Array[0..7] of typeTelegram`, `DInt`, `DInt` | Telegrams from the PLC |
| `fromVision.slots`, `head`, `tail` | same | Telegrams from the vision simulator |
| `toVisionOverruns`, `fromVisionOverruns` | `DInt` | Telegrams lost to a full buffer |

## 5. Operator commands (`CellCmd`)

Written from a watch table. The HMI is a stretch goal.

| Member | Type | Meaning |
|---|---|---|
| `reqMode` | `Int` | `0` Stop, `1` Auto, `2` Step, `3` Manual |
| `cmdStep` | Bool | In Step mode, run one pick cycle. Set to `TRUE`; the logic clears it |
| `cmdReset` | Bool | Reset a safe stop or a robot fault. Set to `TRUE`; the logic clears it |
| `cmdClearMetrics` | Bool | Zero the metrics. Cleared by the logic |
| `cmdAddOrder` | Bool | Append `newOrder` to the queue. Cleared by the logic |
| `newOrder.orderId`, `.quantity` | `DInt`, `Int` | The order to add |
| `newOrder.productId` | `String[12]` | Must match a product in `Products` |
| `manSrcInConveyor`, `manSrcOutConveyor`, `manSrcStop`, `manSrcClamp`, `manOrdInConveyor`, `manOrdOutConveyor`, `manOrdStop`, `manOrdClamp` | Bool | Manual-mode requests for the matching outputs, subject to the interlocks |
| `manSrcToteRequest`, `manOrdToteRequest` | Bool | Manual-mode tote requests (added in Phase 3, so a tote can be brought in without an order) |

**Until `ExecuteOrder` exists (Phase 5), in Auto and Step** the same bits are read as requests to the tote positions: `man…ToteRequest` a rising edge asks for a tote; `man…Clamp` `TRUE` clamps the tote at the stop; `man…OutConveyor` `TRUE` releases it, and must be set back to `FALSE` afterwards. The other `man…` bits are ignored in these modes. This placeholder is removed with `ExecuteOrder`.

## 6. Simulation control (`SimControl`)

Written from a watch table to provoke the failures of the acceptance tests. Defaults are what the brief gives, or this draft's proposal where marked.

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
| `sourceItemWeightG` | `Int` | 250 (proposed) | Unit weight of the items on the next source tote; matches product `PRD-A`. The scale rises by this much per item placed |
| `toteArrivalMs` | `Int` | 3000 | Time from a tote request to its arrival |
| `scaleNoiseG` | `Int` | 2 | Scale noise, ± grams |
| `simLightCurtainBroken`, `simDoorOpen` | Bool | `FALSE` | Break a guard (AT-07) |
| `randomSeed` | `DInt` | fixed | Seed for the random generator, so runs repeat |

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
| `orderState`, `pickCycleState` | `Int` | Current state constants |
| `pauseReason` | `Int` | `0` none, `1` starved, `2` vision, `3` robot, `4` safety |
| `activeOrderId` | `DInt` | The order being executed |
| `itemsPicked` | `Int` | Items confirmed so far for it |
| `lastResult` | `Int` | The last pick-cycle result code |
