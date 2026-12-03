---
title: Generate a Batch of Images with ComfyUI
category: inference
type: cookbook
runtime: Nebius Serverless Job
frameworks: [ComfyUI, PyTorch, SDXL Turbo]
keywords: [image generation, workflow, batch inference, preemptible]
difficulty: intermediate
---

# Generate a batch of images with ComfyUI

Turn three art directions into three 512 × 512 PNGs with SDXL Turbo. A Nebius Serverless Job runs the same nine-node ComfyUI graph for each prompt on a price-capped preemptible H100 VM. Each finished image goes straight to your private Object Storage bucket, so you can recover it even if the Job stops partway through the batch.

The inputs in `prompts.json` describe a gardening robot beside a canal, in a greenhouse and on a rooftop. Each has a fixed seed. The Job loads the public fp16 checkpoint once, uses one Euler ancestral sampling step per image and runs the ComfyUI backend inside the container. The API listens on loopback. You can download the PNGs and their manifest without opening a ComfyUI editor.

On November 28, 2026, the Job completed all three prompts on one price-capped preemptible H100 in **7 minutes 39 seconds** from creation to completion. The first PNG reached Object Storage after about 7 minutes 36 seconds. The greenhouse result zooms in on the pruning shears and tomato. The canal and rooftop images show the robots against the wider city scenes.

![Blue robot beside canal tulips, yellow pruning shears in a greenhouse and a red robot in a rooftop garden](docs/media/results.jpg)

Open an original PNG from the recorded run. [Canal](examples/images/canal.png) · [Greenhouse](examples/images/greenhouse.png) · [Rooftop](examples/images/rooftop.png)

## 1. Set up the Job and output location

From the companion checkout, open `comfyui-image-generation`. For a standalone copy, open the folder containing `workflow-api.json`. You need Python 3.10+, Bash, a signed-in Nebius CLI, an AWS CLI profile for your bucket and access to Nebius Serverless Jobs. Install the Nebius CLI if needed, then use `nebius profile create` to sign in. [Nebius CLI setup](https://docs.nebius.com/cli/install)

The public SDXL Turbo checkpoint comes with the Stability AI Community License. Check its research and commercial use terms for your project before downloading the weights. [License supplied with this model revision](https://huggingface.co/stabilityai/sdxl-turbo/blob/71153311d3dbb46851df1931d3ca6e939de83304/LICENSE.md)

In the Nebius Console, select your project and gather the following identifiers.

- Under Networking, choose an internet-enabled subnet in a project offering the `gpu-h100-sxm` platform and `1gpu-16vcpu-200gb` preset. The Job pulls its container and downloads the ComfyUI source, dependencies and 6.94 GB model. It uses a 100 GiB disk. The example below uses `eu-north1`.
- Under Billing → Pricing → Pricing policy, select an existing policy for that H100 platform with a maximum GPU-hour price you accept. Disk and Object Storage have separate charges. Capacity and the current Spot price affect scheduling. [Pricing policies](https://docs.nebius.com/signup-billing/manage-pricing-policy)
- In Object Storage, choose a private bucket in the same region. Configure your local AWS CLI for read access, for example with `aws configure --profile nebius-cookbook` and `export AWS_PROFILE=nebius-cookbook`. The Job needs an S3 access key with permission to list the bucket and read and write its output prefix. A service account with the `storage.object-editor` role on the bucket can do this. [S3 access keys](https://docs.nebius.com/iam/service-accounts/access-keys)
- In Cryptography → SecretStash, select a secret containing the text entries `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` for the Job's S3 access. The submitting identity needs permission to read this secret's payload. Only the secret ID goes in the settings below. [Create a secret](https://docs.nebius.com/mysterybox/secrets/create)

Set these variables in your shell. Choose a fresh output prefix for each batch definition.

```bash
export NEBIUS_PROJECT_ID='YOUR_PROJECT_ID'
export NEBIUS_SUBNET_ID='YOUR_SUBNET_ID'
export SPOT_PRICING_POLICY_ID='YOUR_H100_PRICING_POLICY_ID'
export S3_SECRET_ID='YOUR_SECRET_ID'
export NEBIUS_REGION='eu-north1'
export RUN_ROOT='s3://YOUR_BUCKET/comfy-garden-01'
export JOB_NAME='comfy-garden-01'
```

## 2. Run the three prompts

Read `prompts.json`. Keep the bundled prompts for your first run. The launcher sends that file, `workflow-api.json` and the worker from your local checkout directly to the Job.

```bash
bash scripts/submit.sh --dry-run &&
bash scripts/submit.sh --async
```

Open Serverless AI → Jobs, select your Job and open its logs. A successful fresh run prints `Completed 3 images, reused 0` and reaches **Completed**. The Job has a one-hour timeout.

## 3. Inspect the images

```bash
bash scripts/download.sh
```

Open `results/images/canal.png`, `greenhouse.png` and `rooftop.png` from the same folder. Compare the robot, setting and camera angle with each prompt. The download checks that each file is a 512 × 512 PNG and that its SHA-256 matches the value in `results/manifest.json`. The manifest also records the model revision, prompts, seeds and which images the Job reused. Each image embeds the ComfyUI API graph that produced it.

To render your own batch, change the text, unique IDs and seeds in `prompts.json`. Choose a new Job name and storage prefix, then repeat steps 2 and 3.

## What if the Job is interrupted?

Wait for the previous Job to reach a terminal state. Keep the same source files and storage prefix, choose a new Job name and resubmit.

```bash
JOB_NAME=comfy-garden-retry bash scripts/submit.sh --dry-run &&
JOB_NAME=comfy-garden-retry bash scripts/submit.sh --async
```

The worker checks each saved PNG's dimensions, graph fingerprint, embedded graph and checksum. It reuses matching files, renders missing images and writes the manifest after the entire batch finishes. A mid-image interruption can repeat one render. Run one Job at a time per prefix.

## 4. Clean up

Confirm the Job is **Completed** or in another terminal state in Serverless AI → Jobs. A terminal Job releases its compute. Your PNGs and manifest stay in Object Storage until you remove them. [Managing Jobs](https://docs.nebius.com/serverless/jobs/manage)

## Reproduce the offline checks

```bash
python3 -m venv .venv
.venv/bin/python -m pip install Pillow
.venv/bin/python -m unittest discover -s tests -v
```

The recipe uses [ComfyUI v0.3.59](https://github.com/Comfy-Org/ComfyUI/tree/72212fef660bcd7d9702fa52011d089c027a64d8) and a pinned [SDXL Turbo checkpoint](https://huggingface.co/stabilityai/sdxl-turbo/tree/71153311d3dbb46851df1931d3ca6e939de83304). See the [validation record](VALIDATION.md) for run evidence.

## Run with an agent

> From `comfyui-image-generation`, run the offline tests and inspect the three bundled prompts. Use my configured project, subnet, existing private bucket, S3 SecretStash reference and approved capped H100 pricing policy. Check the selected policy's platform and maximum price and use the one-hour timeout. Ask for missing settings or spend authorization. Dry-run and submit one Job using `scripts/submit.sh`, watch it to a terminal state and download the results with `scripts/download.sh`. Verify each of the three 512 × 512 PNGs and the manifest. On interruption, use the same prefix and inputs for a separately authorized retry. Report image paths, reused count and final compute state.
