---
title: Test Whether Qwen Picks the Right Tool After a Prompt Change
category: inference
type: cookbook
runtime: Nebius Serverless Job
frameworks: [vLLM, Qwen]
keywords: [evaluation, tool selection, prompt regression, preemptible]
difficulty: intermediate
---

# Test Whether Qwen Picks the Right Tool After a Prompt Change

Give Qwen the same 2,000 requests twice, changing only the instructions it uses to pick a tool. Compare each choice with the tool recorded for that request and see exactly where the edit helped or hurt. The model returns its choice without executing any tools.

A single Nebius Serverless Job runs both prompts on a price-capped preemptible GPU VM. On your laptop, you generate an HTML report that shows the request, the expected tool and what each prompt picked. A CSV lists every changed prediction.

![Tool-selection report with both prompts’ answers alongside the expected tool](docs/media/tool-review.png)

To explore the recorded run first, open `examples/review/report.html` in the recipe folder. To test your own prompt, follow the steps below.

## 1. Set up

In the companion checkout, run `cd tool-prompt-regression`. If you unpacked the recipe by itself, open a terminal in the folder containing `worker.py`. You need Python 3.10+, Bash, the [Nebius CLI](https://docs.nebius.com/cli/install), the AWS CLI, and a [Nebius AI Cloud account](https://docs.nebius.com/signup-billing/sign-up) with access to paid Serverless Jobs. Sign in with `nebius profile create` if this is your first CLI run.

Gather these in the [Nebius console](https://console.nebius.com):

- Copy your project ID from the project selector and the ID of an internet-enabled subnet from Networking → Virtual Networks → Subnets. Check that the project offers a one-GPU preemptible preset and 100 GiB of disk. Our configuration uses an H100 in `eu-north1`.
- Under Billing → Pricing → Pricing policy, select a policy for that project and GPU platform with a maximum price per GPU-hour you accept. The cap applies to the GPU; disk and Object Storage are billed separately. Scheduling depends on both price and capacity. [Pricing policies](https://docs.nebius.com/signup-billing/manage-pricing-policy)
- Choose a private regional bucket. Use an [S3 access key](https://docs.nebius.com/iam/service-accounts/access-keys) with `storage.object-editor` access to it. Configure your local AWS CLI with this key, for example with `aws configure --profile nebius-cookbook` and `export AWS_PROFILE=nebius-cookbook`. Choose the bucket’s region as the default region. If your existing AWS CLI profile already accesses the bucket, use that profile.
- Give the Job access to the same bucket. In Cryptography → SecretStash, use a secret whose two **text entries** are named exactly `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY`. Use **Add pair** for the second entry. Copy the secret ID (`mbsec-…`). Your submitting identity needs permission to read its payload (the role is `mysterybox.payload-viewer`). [Create a secret](https://docs.nebius.com/mysterybox/secrets/create)

Fill in these values and choose a new prefix. Only identifiers go in this file.

```bash
cat > .env <<'ENV'
export NEBIUS_PROJECT_ID="YOUR_PROJECT_ID"
export NEBIUS_SUBNET_ID="YOUR_SUBNET_ID"
export GPU_PLATFORM="gpu-h100-sxm"
export GPU_PRESET="1gpu-16vcpu-200gb"
export NEBIUS_REGION="eu-north1"
export SPOT_PRICING_POLICY_ID="YOUR_CAPPED_POLICY_ID"
export S3_SECRET_ID="YOUR_SECRET_ID"
export RUN_ROOT="s3://YOUR_BUCKET/tool-prompt-review-01"
export JOB_NAME="tool-prompt-review-01"
ENV
source .env
```

## 2. Run both prompts on the same requests

The 2,000 [Toucan requests](data/SOURCE.md) are bundled. Keep the baseline in `prompts/current.txt`. Put the wording you want to test in `prompts/candidate.txt`, or use the bundled edit, which tells Qwen to prefer a more specific tool. Each pair uses the same model, request and tool menu. Upload the cases and submit the Job:

```bash
bash scripts/upload.sh &&
bash scripts/submit.sh --dry-run &&
bash scripts/submit.sh --async
```

Under Serverless AI → Jobs, open your Job and watch Logs. Our November 28 run took about 12 minutes from submission to completion, including the image pull and model load. Wait for **Completed** and **2,000 paired cases** (`"paired": 2000` in the last log line). A single model instance handles both variants, for 4,000 predictions. The Job times out after one hour.

## 3. Inspect the tool choices that changed

Run these commands in the same terminal. To use a new terminal, return to the recipe folder, source `.env` and select your AWS profile again.

```bash
bash scripts/download.sh &&
python3 report.py --current predictions/current.jsonl --candidate predictions/candidate.jsonl --output report
```

Open `report/report.html` and start with **Previously correct, now wrong**. Read the request alongside the expected tool and both answers. Then review the fixes. Use `changes.csv` for the full list and `summary.json` for totals.

In the November 28, 2026 run with Qwen3-4B-Instruct-2507, the edit fixed five requests and broke eight. For example, someone asked to find living-room images on Pinterest. The baseline chose search. The edited prompt chose search **and download**, adding an action the user never requested. This is the kind of change to look for before adopting a new prompt.

To test your own wording, edit `prompts/candidate.txt`, choose a new Job name and prefix, then repeat steps 2–3. The launcher uploads the worker and both prompts from this checkout. The scorer runs locally and can reread saved predictions at any time.

## What if the Job is interrupted?

**Each finished batch saves both prompts’ answers to Object Storage.** Wait for the previous Job to finish or stop. Keep the same prefix, data, worker and prompts; give the retry a new Job name:

```bash
JOB_NAME=tool-prompt-review-retry bash scripts/submit.sh --async
```

The worker skips saved batches and repeats any unfinished batch of up to 32 requests. Submit only one Job at a time against a prefix. Use a new prefix if you change the experiment.

## 4. Clean up

Once the Job shows Completed, its compute has been released. Cancel an unwanted running Job from the Jobs page. Keep the downloaded predictions and report for review. When finished, delete only this experiment’s prefix from your bucket and any credentials or pricing policy you created solely for the exercise.

[Validation and recorded results](VALIDATION.md)
