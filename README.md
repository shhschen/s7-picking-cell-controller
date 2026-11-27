# s7-picking-cell-controller

An S7-1500 **cell controller for a goods-to-person robotic piece-picking station**, written in SCL for TIA Portal V21. It brings source and order totes in and out, asks a vision system where to pick, tells a robot to execute the pick, checks the result on a scale, and is meant to recover on its own from the ways picking fails.

Everything runs in simulation, with no hardware. The robot, the vision system, the conveyors, the clamps and the scale are simulated by blocks in the project. They answer through the same signals and telegrams a real device would use, so the control logic does not know it is talking to a simulation.

## Status

Work in progress. Be aware of what is and is not done:

- **Done:** the interface design, the data types and data blocks, the plant simulation, the input/output mapping, the tote-position state machines and the cell supervisor, the fault log, and the organization blocks. All of it compiles in TIA Portal V21 for a CPU 1516-3 PN/DP.
- **Not done:** nothing has been run yet. S7-PLCSIM is not installed, so no behavior has been verified beyond the compiler. The robot and vision simulators, the order execution, the recovery logic and the safety handling are still to be written.

This README will say so until that changes.

## Where to read

| File | What it holds |
|---|---|
| [`docs/architecture.md`](docs/architecture.md) | Layers, the simulation boundary, the blocks, the state machines, the design decisions |
| [`docs/interface_spec.md`](docs/interface_spec.md) | The telegrams and handshakes between the PLC, the robot and the vision system |
| [`docs/io_list.md`](docs/io_list.md) | Every signal, with address and direction |
| [`docs/build_order.md`](docs/build_order.md) | How the sources in `src/` go into a TIA Portal project, in the order that compiles |
| [`docs/ob_setup.md`](docs/ob_setup.md) | The organization blocks, which are created in TIA Portal rather than imported |

## Repository layout

- `src/` holds the block sources as text: UDTs (`.udt`), data blocks (`.db`) and SCL blocks (`.scl`), plus the PLC tag list (`plc_tags.tsv`). Import them with **External source files**, **Generate blocks from source**.
- `docs/` holds the design documents.
- `tools/` holds helper scripts. They use their own Python virtual environment, which is not committed.

The TIA Portal project itself (`.ap21`) is binary and cannot be compared line by line, so it is not in the repository.

## Requirements

- TIA Portal V21, STEP 7 Professional
- S7-PLCSIM V21 to run it (not yet used)

## License

MIT, see [`LICENSE`](LICENSE).
