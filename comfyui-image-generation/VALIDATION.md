# Validation

## Runtime and inputs

- Linux amd64 PyTorch 2.8.0 CUDA 12.8 runtime image digest `sha256:417bd75df6365104c283ea4c1651fb3530d9eb5a4c2fafa51943cff2a94e6385`.
- ComfyUI v0.3.59, commit `72212fef660bcd7d9702fa52011d089c027a64d8`. The startup script checks the source archive SHA-256 before extraction.
- SDXL Turbo `stabilityai/sdxl-turbo@71153311d3dbb46851df1931d3ca6e939de83304`. The worker verifies the 6,938,081,905-byte checkpoint against SHA-256 `e869ac7d6942cb327d68d5ed83a40447aadf20e0c3358d98b2cc9e270db0da26`.
- The API graph was extracted from the PNG metadata of a previous interactive ComfyUI Devlab session. Its nine execution nodes match the Devlab workflow, including all 12 graph links. The batch varies only the positive prompt, seed and output name.

## Offline checks on November 28, 2026

`python3 -m unittest discover -s tests -v` passed four tests, covering graph wiring, immutable per-prompt graph construction, input validation and storage reuse checks against a PNG with an embedded graph. The source graph matched the historical Devlab PNG's embedded graph exactly. Each shell script passed `bash -n`. The download script passed a three-image fixture run and preserved the verified local images when a fixture object was corrupted. The three ComfyUI HTTP routes and all sampler nodes were checked against the pinned ComfyUI source.

## Live Job on November 28, 2026

The bundled three-prompt batch ran in `eu-north1` on one preemptible `gpu-h100-sxm`, preset `1gpu-16vcpu-200gb`, with an existing capped pricing policy, 100 GiB container disk, 8 GiB shared memory, one-hour timeout and restart policy `never`. The launcher submitted local copies of the source, workflow and prompts using `bash scripts/submit.sh --async` after the dry run. This was a fresh output prefix.

The API recorded creation at 14:56:35.079 UTC and completion at 15:04:13.691 UTC. The first PNG, `canal.png`, had an Object Storage last-modified time of 15:04:11 UTC, about 7 minutes 36 seconds after Job creation. The full batch took 458.6 seconds including provisioning, setup and model download. Final state was `COMPLETED`. The manifest reports three new images and zero reused. The original PNGs in [examples/images](examples/images) were downloaded from Object Storage. Each decoded as a 512 × 512 PNG. Its embedded API graph matched the corresponding prompt and seed, and its checksum matched the [manifest](examples/manifest.json).

| Scene | Seed | Bytes | SHA-256 |
| --- | ---: | ---: | --- |
| Canal | 0 | 416,313 | `031ee5dc67b4322f6b78ac19b7aa86149266a37e07ac704568811ea26e5e8eac` |
| Greenhouse | 21 | 380,054 | `dcb03f4f13138692a46860bffbf000bf8ac9adf989a5fe8510396b74e5149cb7` |
| Rooftop | 42 | 331,780 | `9b874588c29a01b1c4a868f72a3c03dcef2e4fe464b936c162d309d1fd9ff776` |

The first image shows a blue robot among pink tulips beside the canal. In the greenhouse image, pruning shears dominate the close-up. The rooftop image shows the red robot against a sunlit skyline. Only the presentation gallery adds branding. The example PNGs preserve the original Job output.

The earlier Devlab workflow ran on on-demand L40S capacity. This H100 batch used a separate Serverless Job. Reuse was tested with local fixtures. No live preemption or retry occurred during this run. The run's invoiced cost was not measured.
