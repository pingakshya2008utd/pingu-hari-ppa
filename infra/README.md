# AWS machines

Rents one machine at a time on a fixed IP. Connecting to it starts it, and it saves everything and terminates itself when idle.

## Daily use

| To | Do this |
| :--- | :--- |
| Start and connect | Connect to `ppa` in VS Code Remote Explorer, or run `ssh ppa`. If no machine is running, a pop-up asks before starting one |
| Start a specific machine | `infra/start.sh ppa-cpu` on your Mac |
| Save and terminate | `infra/finish.sh` on your Mac, or `ppa finish` on the machine. Run it; do not `source` it |
| Run a long job | `ppa run 10 "python train.py"` on the machine: at most 10 hours, then save and terminate |
| Add an API key | `ppa secret NAME` on the machine, then open a new terminal |
| See the idle time | `ppa idle` |

| Machine | Type | Use |
| :--- | :--- | :--- |
| `ppa-cpu` | m7a.4xlarge, 16 vCPU | Default. Code and labeling |
| `ppa-dev` | g6.8xlarge, 24 GB GPU | Development on a GPU |
| `ppa-train` | g6e.8xlarge, 48 GB GPU | Full training |
| `ppa-label` | c7a.32xlarge, 128 vCPU | Large label runs |

The GPU machines need a G-instance limit of at least 32 vCPU. They have not been tested yet.

## What is kept

| Location on the machine | Kept in |
| :--- | :--- |
| `/data` | S3. Files deleted from `/data` are not deleted from S3, so they come back |
| Software, home folder, VS Code extensions | A private machine image. The newest two are kept |
| Secrets from `ppa secret` | AWS Parameter Store, encrypted. Loaded into memory at boot |
| `/scratch` | Nowhere. It is wiped each time |

Do not put keys in `/data` or `.bashrc`, because those are copied to S3 or the image.

## Shutdown rules

After 2 idle hours the machine saves `/data`, checks the copy, saves its image and terminates. A `ppa run` job, CPU, GPU or network use, typing in a terminal, and file changes in `/data` count as activity. An open but unused SSH or VS Code window does not. Set `IDLE_HOURS=4` before `start.sh` to change the limit.

If a save fails, or a `ppa run` job hits its time limit, the machine stops instead of terminating and keeps its disk. `start.sh` restarts a stopped machine. With `ppa finish`, a failed save leaves the machine running.

**`shutdown` and `poweroff` terminate the machine and delete its disk without saving.** Use `ppa finish` or `ppa stop`.

## Files

| File | Purpose |
| :--- | :--- |
| `start.sh` | Launches a machine from the newest image and restores `/data` |
| `finish.sh` | Saves everything and terminates |
| `connect.sh` | SSH ProxyCommand behind `ssh ppa`; asks before starting a machine. macOS only |
| `ppa` | Installed on each machine: saving, imaging, secrets, idle check |
| `setup.sh` | Installs the pinned toolchain on a plain machine. Only needed to rebuild the image |
| `env.example.sh`, `iam-policy.example.json` | Templates for the account-specific files, which are not committed |

## First-time setup in a new AWS account

You need the AWS CLI and a login under a profile named `ppa`.

1. Create a private, versioned S3 bucket; an Elastic IP; a security group that allows port 22 from your address only; and an EC2 key pair named `ppa`, with its private key at `~/.ssh/ppa`.
2. Replace `ACCOUNT_ID` and `YOUR_BUCKET` in `iam-policy.example.json`. Create an IAM role and an instance profile, both named `ppa-ec2`, with that policy. The role must trust `ec2.amazonaws.com`.
3. Copy `env.example.sh` to `env.sh` and fill it in. The scripts assume `us-east-1` and a default VPC.
4. Add this to `~/.ssh/config`:

   ```
   Host ppa
     ProxyCommand /full/path/to/infra/connect.sh
     HostName YOUR_ELASTIC_IP
     User ubuntu
     IdentityFile ~/.ssh/ppa
     IdentitiesOnly yes
   ```

5. In VS Code settings, set `"remote.SSH.connectTimeout": 900`, because a start takes a few minutes.
6. Run `infra/start.sh ppa-cpu`, copy `setup.sh` to the machine, and run it there. Then run `ppa finish` to save the first image. The first image took over an hour; later ones took a few minutes or less.
