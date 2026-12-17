# ML checklist

Checks for code the PR adds or changes. A gap in code the PR doesn't touch is not reported.

The grill skill's `lenses/ml.md` and `lenses/data.md` cover what to decide before the code exists; this checklist covers what to check in code that exists.

For each item, find the code path the PR touches and check it. Cite `path:line` for every finding.

## Data

- **Leakage and splits.** Train, validation and test sets don't overlap, including through near-duplicates or shared groups (same subject, session, source) that should stay on one side. Statistics used for normalisation, vocabularies or feature selection are fitted on the training split only. No label or future information reaches the inputs. The split is fixed or seeded, so it is the same across runs and resumes.
- **Data loaders.** Shuffling is on for training and off for evaluation. `drop_last`, batch size and sampler choices don't silently drop or repeat evaluation samples. With several workers, each worker is seeded and no worker repeats another's samples. Collate functions pad and mask correctly. Labels stay aligned with their inputs after every transform.

## Tensors

- **Shapes, dtypes, devices, broadcasting.** Shapes match what each operation expects; no broadcast silently turns `(N,)` against `(N, 1)` into `(N, N)`. Dtypes are what the maths needs (no integer division, no float16 overflow in a loss or a sum, no lossy cast of labels or indices). Every tensor in an operation is on the same device; nothing is moved to the GPU or CPU inside a hot loop without need. Reductions use the intended axis.

## Training

- **Train/eval mode.** The model is switched to eval mode for evaluation and back to train mode afterwards, so dropout and batch norm behave. Evaluation runs without gradients.
- **Gradient flow.** Every parameter meant to learn gets a gradient; nothing needed is detached or frozen by mistake; frozen parts really are frozen. The loss is computed on the right outputs and targets.
- **Gradient accumulation, scheduler, clipping.** With gradient accumulation, the loss is scaled by the number of accumulation steps, the optimizer steps and gradients are zeroed once per accumulated batch, and a partial last group is handled. The learning-rate scheduler steps at the unit it was configured for (optimizer step, not micro-batch, unless stated), so its total length matches the real number of optimizer steps. Clipping applies to the accumulated gradients, just before the optimizer step (after unscaling when a gradient scaler is used).
- **Resume.** A checkpoint holds everything needed to continue as if uninterrupted: model, optimizer, scheduler, gradient scaler, step or epoch counters, and random states. Resuming restores all of them and continues from the right step without repeating or skipping data.

## Evaluation

- **Metrics.** Each metric matches its definition: the right averaging (micro, macro, per sample), the right handling of padding and ignored labels, and accumulation over the whole set rather than an average of per-batch values when the two differ. Thresholds and argmax are on the right axis. The metric reported is the one the contract asks for.

## Reproducibility

- **Seeding and determinism.** Seeds are set for every random source used (Python, NumPy, the framework, loader workers) and recorded with the results. Where the contract asks for determinism, non-deterministic operations are flagged or avoided.

## Results

- **Results storage and the save/reload round trip.** Results, checkpoints and configs are written where the contract says, with enough metadata (config, seed, code version, data version) to tell runs apart. A run can't silently overwrite another run's results. What is saved can be loaded back by the code that reads it, with the same keys, shapes and dtypes; a save/reload test proves it.

## Test coverage

Each risky path the PR touches (data loading and splits, the training step, resume, metrics, save/reload) has a tiny-scale test that runs without GPU, network or real data: a few samples, a tiny model, a temp folder. A missing test on a risky path is a finding. So are tests that duplicate another test, test speculative code paths nothing uses, or mock so much that they no longer exercise the code under review.

## Simplicity and comments

- Needless abstraction (a class or layer with one user and no reason) and speculative options (flags, parameters or branches nothing uses yet) are findings.
- Comments say what a class or function does. A comment that narrates edit history ("changed X to Y", "now uses ...") or cites a ticket is a finding, as is a comment that no longer matches the code.
