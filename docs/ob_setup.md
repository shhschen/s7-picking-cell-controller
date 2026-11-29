# Organization blocks

> **Status: Phase 3, batch 3e. The seven OBs exist and compile (2026-11-27); [`src/organization_blocks.scl`](../src/organization_blocks.scl) holds their text exactly as TIA exports it, with the code below as the paste you make when creating them.** The organization blocks (OBs) are created in TIA Portal and their code pasted in, not imported from a source file. An OB's type and number come from the dialog, and the start-information variables an OB needs depend on that type; creating it in the dialog is the safe way to get them right. After the OBs compile, **Generate source from blocks** exports them, and the exported text replaces this page's code in `src/` (see [`build_order.md`](build_order.md)).

All OBs use the language **SCL**. Create them last, after the data blocks and `WriteFaultLog` (steps 10 to 12 of `build_order.md`), because their code refers to those.

## 1. Create the OBs

In the project tree: **Program blocks**, **Add new block**, **Organization block**. Pick the type from the list, set the name and the language, leave **Automatic** number on, and confirm that the dialog shows the number in the table.

| Name | Type in the list | Number | Notes |
|---|---|---|---|
| `MainCycle` | Program cycle | 1 | Replaces the `Main` OB the project starts with, which is in LAD. Delete `Main` first, then create this one. If TIA refuses to delete it, create `MainCycle` with whatever number it offers and leave `Main` empty: several program-cycle OBs run in number order |
| `PlantSimulation` | Cyclic interrupt | 30 | **Set the cycle time to 10 ms** (10000 µs) in the dialog, or afterwards under the OB's properties, **General**, **Cyclic interrupt**. Phase shift 0 |
| `Startup` | Startup | 100 | |
| `TimeError` | Time error interrupt | 80 | |
| `DiagnosticError` | Diagnostic error interrupt | 82 | |
| `RackError` | Rack or station failure | 86 | |
| `ProgrammingError` | Programming error | 121 | |

Leave each OB's start-information variables (the temp variables TIA puts in the interface) as they are.

## 2. The code

Paste only the statements, below the interface table. Each OB's comment lines are part of the paste.

### `MainCycle` (OB1)

```
// The main cycle: read the field, decide, write the field. The order matters.
"InstMapInputs"();    // FB MapInputs, called through its instance DB
"InstControlCell"();  // FB ControlCell, called through its instance DB
"MapOutputs"();       // FC MapOutputs: no instance DB, so it is called by its own name
```

The names look inconsistent but follow one rule. A function block (FB) keeps its data in an instance DB, and in SCL a single-instance FB is called by the name of that DB: `"InstMapInputs"` is the instance DB of the FB `MapInputs`, and `"InstControlCell"` that of the FB `ControlCell`. A function (FC) has no memory and no instance DB, so it is called by its own name: `MapOutputs` is an FC. The same rule holds in OB30 below.

### `PlantSimulation` (OB30, every 10 ms)

```
// The plant simulation only. The control logic is in OB1 and does not run here.
// The order matters: the robot reads the tote sensors the plant has just written, and
// the vision system reads the item count the robot has just changed.
"InstSimulatePlant"(tickMs := "OB30_INTERVAL_MS");
"InstSimulateRobot"(tickMs := "OB30_INTERVAL_MS");
"InstSimulateVision"(tickMs := "OB30_INTERVAL_MS");
```

The second line is added in batch 3f (steps 14 to 16 of `build_order.md`), the third in batch 4b (steps 20 to 22).

The constant `OB30_INTERVAL_MS` and the cycle time of the OB must say the same thing: the simulation counts time in calls of this OB, not from a clock.

### `Startup` (OB100)

```
// Warm restart. The non-retentive data (the instance DBs, CellIn, CellOut, the logs)
// went back to its start values before this OB runs, so every state machine
// starts in its first state. The first record of every run is this one.
"WriteFaultLog"(logSource := 100, logCode := 0, logDetail := 0);
```

### `TimeError` (OB80), `DiagnosticError` (OB82), `RackError` (OB86), `ProgrammingError` (OB121)

Each has the same one statement, with its own number:

```
"WriteFaultLog"(logSource := 80, logCode := 0, logDetail := 0);
```

Use `82`, `86` and `121` in the other three. **Having these OBs is what keeps the CPU in RUN:** without OB80 a cycle-time overrun sends the CPU to STOP, and without OB121 so does a programming error. The OBs only log. They do not yet say *which* error it was, because the start-information variables differ per OB; the details (fault ID, address, block) are added once the variable names of the created OBs are known.

## 3. After creating them

- Compile hardware and software, no errors.
- OB30 is priority 8 by default and interrupts OB1 (priority 1). That is why every variable has one writing OB (`architecture.md` section 6).
- The three comments on the OB1 calls (FB through its instance DB, FC by its own name) were written into this page and into `src/organization_blocks.scl` by hand, not exported. Paste them into `MainCycle` in TIA Portal as well, so that the project holds the same text, and refresh `src/organization_blocks.scl` with a new export: its `PlantSimulation` still lacks the `InstSimulateVision` line.
- Nothing runs until S7-PLCSIM is available.
