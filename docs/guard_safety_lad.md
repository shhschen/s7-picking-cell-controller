# GuardSafety in LAD

> **Status: Phase 6, batch 6a. The block is built by hand in TIA Portal and compiles, with `ControlCell` calling it (steps 29 and 30 of [`build_order.md`](build_order.md)). It has not been run: the installation of S7-PLCSIM was not approved, so the tests in section 6 have not been done.** `GuardSafety` is the one block of this project written in ladder logic (LAD), because an interlock with a latch reads naturally as contacts and coils. Everything else is SCL. TIA Portal can export a LAD block only as XML, so the repository keeps the logic here as text, as the exported file [`src/guard_safety.xml`](../src/guard_safety.xml) (SIMATIC ML, exported on 2026-12-08; it has not been imported into another project to test the round trip), and as a screenshot of the four networks as built (2026-12-01): [`images/01_guard_safety_lad.png`](images/01_guard_safety_lad.png).

**This is a baseline that shows the sequence, not a safety function.** A real cell implements the guard logic in a safety PLC or a safety relay with rated devices. The project's CPU is an F-CPU, but this block is ordinary logic: it runs in the standard program, reads ordinary inputs and is not an F-program, and the CPU is simulated, not real. The README says so.

## 1. What it does

| Rule | Detail |
|---|---|
| Stop | The latch sets the moment the light curtain is broken **or** the door is open. A broken wire reads `FALSE` on a normally closed input, so a wire fault stops the cell too |
| What the stop does | `ControlCell` takes the robot's enable away (a move is aborted), stops the conveyors, leaves the clamps as they are and blocks new pick cycles. The pause reason is 4 (safety) |
| Restart | Needs **both** guards closed **and** a rising edge of `cmdReset`. Closing the door alone does not restart the cell |
| After power-up | The latch starts cleared. The cell does not start by itself: the mode is Stop until the operator requests one |

## 2. Create the block

1. In the project tree: **Program blocks**, **Add new block**, **Function block**.
2. Name `GuardSafety`, language **LAD**, leave **Automatic** number on, confirm.
3. Leave **Optimized block access** on (the default, as in every block of this project).

## 3. The interface

In the interface table at the top of the editor, add these. Type the name and the data type; the **Default value** column stays empty.

| Section | Name | Data type | Comment |
|---|---|---|---|
| Input | `isLightCurtainClear` | `Bool` | `TRUE` = beam unbroken (normally closed) |
| Input | `isDoorClosed` | `Bool` | `TRUE` = door closed (normally closed) |
| Input | `cmdReset` | `Bool` | The operator's reset, one scan long |
| Output | `isGuardClosed` | `Bool` | Both guards are closed right now |
| Output | `isSafeStop` | `Bool` | The latch: the cell is in a safe stop |
| Static | `statLatched` | `Bool` | The latch itself |
| Static | `statResetMem` | `Bool` | Edge memory for the reset contact |

## 4. The four networks

Build each network as described. **Instructions** are in the task card on the right, under **Basic instructions**, **Bit logic operations**; you can also type `--|  |--` shortcuts, but dragging is easier at first. To fill an operand, double-click the `<??.?>` above the symbol and type the variable name from the table (TIA offers the interface variables as you type).

**Network 1: both guards closed.** Title: *Both guards closed*.

```
 isLightCurtainClear      isDoorClosed                isGuardClosed
 ----| |------------------| |-----------------------------( )----
```

Two normally open contacts in series, then an assignment coil to `isGuardClosed`.

**Network 2: an open guard sets the latch.** Title: *A guard that is not closed sets the latch*.

```
 isGuardClosed                                          statLatched
 ----|/|-----------------------------------------------( S )----
```

One **normally closed** contact (`-|/|-`) on `isGuardClosed`, then a **Set output** coil (`--(S)`) on `statLatched`.

**Network 3: restart.** Title: *Both guards closed and a reset pulse clear the latch*.

```
 isGuardClosed        cmdReset                          statLatched
 ----| |--------------|P|---------------------------------( R )----
                      statResetMem
```

A normally open contact on `isGuardClosed`, in series with a **P contact** (rising edge, `-|P|-`) whose upper operand is `cmdReset` and whose lower operand is `statResetMem`, then a **Reset output** coil (`--(R)`) on `statLatched`.

**Network 4: the output.** Title: *The latch is the safe-stop signal*.

```
 statLatched                                            isSafeStop
 ----| |-----------------------------------------------( )----
```

A normally open contact on `statLatched`, then an assignment coil to `isSafeStop`.

Why two separate networks for set and reset: they cannot be true together, because the reset network needs `isGuardClosed` and the set network needs the opposite. The reset is also edge-triggered, so a reset that stays set (forced in a watch table, for example) after a guard closes cannot restart the cell by itself.

## 5. Compile and connect

1. Compile the block (right-click, **Compile**, **Software (only changes)**). It must show no errors.
2. Import the new `src/control_cell.scl` (step 30 of [`build_order.md`](build_order.md)): `ControlCell` now declares `instGuard : "GuardSafety"` and calls it, so the block has to exist first.
3. Compile hardware and software once more.

## 6. How it would be checked (not done: S7-PLCSIM is not available)

| Test | Expected |
|---|---|
| Set `SimControl.simLightCurtainBroken` to `TRUE` during a pick | `isSafeStop` `TRUE`, the robot is aborted, the beacon is on, `CellStatus.pauseReason` is 4 |
| Set it back to `FALSE` | Nothing restarts |
| Set `CellCmd.cmdReset` | The latch clears, the pick cycle starts again with a fresh image |
| Open the door and set `cmdReset` while it is open | Nothing clears: both guards must be closed |
