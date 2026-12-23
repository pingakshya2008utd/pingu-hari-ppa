#!/usr/bin/env bash
# usage: infra/start.sh ppa-cpu|ppa-dev|ppa-label|ppa-train
# Starts one machine on the fixed IP from your last saved image, and restores /data from S3.
# If that machine is already running it does nothing; if it is stopped, it starts it again.
# After IDLE_HOURS (default 2) idle, it saves everything and terminates. See infra/ppa.
# Optional MAX_HOURS also stops it after that long, busy or not, keeping its disk.
# Testing: ppa-test or ppa-build with USE_EIP=0; BASE=1 ignores the saved image.
set -euo pipefail
cd "$(dirname "$0")"; . ./env.sh
NAME=${1:?machine name}; MAX_HOURS=${MAX_HOURS:-}; IDLE_HOURS=${IDLE_HOURS:-2}; IDLE_TICK=${IDLE_TICK:-60}; PREFIX=${PREFIX:-current}; USE_EIP=${USE_EIP:-1}
IMAGE_ROLE=${IMAGE_ROLE:-workspace}; SAVE_IMAGE=${SAVE_IMAGE:-1}; ROOT=100; DISK=300
BASE_AMI=/aws/service/deeplearning/ami/x86_64/base-oss-nvidia-driver-gpu-ubuntu-22.04/latest/ami-id
case $NAME in
  ppa-cpu|ppa-build) TYPE=m7a.4xlarge ;;
  ppa-dev) TYPE=g6.8xlarge ;;
  ppa-train) TYPE=g6e.8xlarge ;;
  ppa-label) TYPE=c7a.32xlarge ;;
  ppa-test) TYPE=${TEST_TYPE:-t3.medium} DISK=20 ;;
  *) echo "unknown machine $NAME"; exit 2 ;;
esac

wait_ready() {  # instance-id
  local ip=$EIP r= known=~/.cache/ppa/known-instance
  if [ "$USE_EIP" = 1 ]; then
    aws ec2 associate-address --instance-id "$1" --allocation-id "$EIP_ALLOC" --allow-reassociation >/dev/null
  else ip=$(aws ec2 describe-instances --instance-ids "$1" --query 'Reservations[0].Instances[0].PublicIpAddress' --output text); fi
  for i in $(seq 1 180); do
    r=$(ssh -i ~/.ssh/ppa -o IdentitiesOnly=yes -o ConnectTimeout=5 -o BatchMode=yes -o LogLevel=ERROR -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null ubuntu@"$ip" "$2" 2>/dev/null </dev/null || true)
    [ -n "$r" ] && break
    if [ $((i % 4)) = 0 ]; then case $(aws ec2 describe-instances --instance-ids "$1" --query 'Reservations[0].Instances[0].State.Name' --output text) in
      pending|running) ;; *) echo "$1 has shut down"; return 3 ;; esac; fi
    sleep 5
  done
  # Record the key once per machine, after boot has settled it. A later change on the same machine still triggers SSH's warning.
  if [ "$USE_EIP" = 1 ] && [ "$r" = ok ] && [ "$(cat "$known" 2>/dev/null)" != "$1" ]; then
    ssh-keygen -R "$ip" >/dev/null 2>&1 || true
    ssh-keyscan -T 10 "$ip" 2>/dev/null >> ~/.ssh/known_hosts && echo "$1" > "$known"
  fi
  echo "ready=${r:-timeout} id=$1 ip=$ip"; [ "$r" = ok ]
}

if [ "$USE_EIP" = 1 ]; then
  LOCK=~/.cache/ppa/start.lock; mkdir -p ~/.cache/ppa   # one launch at a time, or two machines could start
  until mkdir "$LOCK" 2>/dev/null; do
    if kill -0 "$(cat "$LOCK/pid" 2>/dev/null)" 2>/dev/null; then sleep 3; else sleep 1; kill -0 "$(cat "$LOCK/pid" 2>/dev/null)" 2>/dev/null || rm -rf "$LOCK"; fi
  done
  echo $$ > "$LOCK/pid"; trap 'rm -rf "$LOCK"' EXIT
  while :; do
    read -r ID STATE HAVE < <(aws ec2 describe-instances --filters Name=tag:Project,Values=ppa-predictor Name=tag:Name,Values=ppa-cpu,ppa-dev,ppa-label,ppa-train \
      Name=instance-state-name,Values=pending,running,stopping,stopped,shutting-down --query 'Reservations[].Instances[].[InstanceId,State.Name,Tags[?Key==`Name`]|[0].Value]' --output text; echo)
    case ${STATE:-} in stopping|shutting-down) sleep 5 ;; *) break ;; esac
  done
  if [ -n "${ID:-}" ]; then
    [ "$HAVE" = "$NAME" ] || { echo "$HAVE ($ID) is $STATE. Run infra/finish.sh first; only one machine can use the fixed IP."; exit 1; }
    if [ "$STATE" = stopped ]; then echo "Restarting stopped $NAME $ID (billing resumes)"; aws ec2 start-instances --instance-ids "$ID" >/dev/null; fi
    aws ec2 wait instance-running --instance-ids "$ID"
    RC=0; wait_ready "$ID" 'cat /run/ppa-ready 2>/dev/null || { [ $(cut -d. -f1 /proc/uptime) -gt 900 ] && echo ok; }' || RC=$?; exit $RC   # 3 = it shut down meanwhile
  fi
fi

OURS() { aws ec2 describe-images --owners self --filters Name=tag:Project,Values=ppa-predictor "Name=tag:Role,Values=$IMAGE_ROLE" Name=state,Values=available --query "$1" --output text; }
AMI=None; [ "${BASE:-0}" = 1 ] || AMI=$(OURS 'sort_by(Images,&CreationDate)[-1].ImageId')
if [ "$AMI" = None ] || [ -z "$AMI" ]; then AMI=$(aws ssm get-parameter --name "$BASE_AMI" --query Parameter.Value --output text); echo "No saved image; using the plain base image"; fi
UD=$(mktemp); trap 'rm -rf "$UD" "${LOCK:-}"' EXIT
{
  echo '#!/bin/bash'
  echo 'export PATH=$PATH:/snap/bin HOME=/root'
  echo "cat > /usr/local/bin/ppa.new <<'PPA_EOF'"; cat ppa; echo PPA_EOF
  echo 'chmod 755 /usr/local/bin/ppa.new; mv /usr/local/bin/ppa.new /usr/local/bin/ppa'
  echo "printf 'BUCKET=$BUCKET\nPREFIX=$PREFIX\nAWS_DEFAULT_REGION=$AWS_REGION\nIDLE_HOURS=$IDLE_HOURS\nIDLE_TICK=$IDLE_TICK\nIMAGE_ROLE=$IMAGE_ROLE\nSAVE_IMAGE=$SAVE_IMAGE\n' > /etc/ppa.env"
  echo 'rm -f /var/lib/cloud/scripts/per-boot/ppa-deadline'
  if [ -n "$MAX_HOURS" ]; then
    echo "printf '#!/bin/bash\n/usr/local/bin/ppa deadline $MAX_HOURS\n' > /var/lib/cloud/scripts/per-boot/ppa-deadline"
    echo 'chmod 755 /var/lib/cloud/scripts/per-boot/ppa-deadline; /var/lib/cloud/scripts/per-boot/ppa-deadline'
  fi
  echo 'command -v aws >/dev/null || for i in 1 2 3; do snap install aws-cli --classic && break; sleep 5; done'
  echo 'command -v jq >/dev/null || { apt-get update -qq; apt-get install -y -qq jq; }'
  echo 'R=ok; /usr/local/bin/ppa _boot || R=failed; /usr/local/bin/ppa setup'
  # A new disk fetches image contents on first read, which is slow. Read the tools now, in the background.
  echo '(for d in /home/ubuntu/.vscode-server /opt/ppa; do [ -d $d ] && find $d -type f -print0 | xargs -0 -r -n 32 -P 24 cat > /dev/null; done; date > /run/ppa-warm) 2>/dev/null &'
  echo "aws s3 sync 's3://$BUCKET/$PREFIX/' /data/ --no-progress --only-show-errors || R=failed"
  echo 'chown -R ubuntu:ubuntu /data; echo $R > /run/ppa-ready'
} > "$UD"
[ "$(wc -c < "$UD")" -lt 16384 ] || { echo "Startup script is over the 16 KB AWS limit"; exit 1; }
TAGS="[{Key=Name,Value=$NAME},{Key=Project,Value=ppa-predictor}]"
IID=
for AZ in $(aws ec2 describe-instance-type-offerings --location-type availability-zone --filters "Name=instance-type,Values=$TYPE" --query 'InstanceTypeOfferings[].Location' --output text); do
  SUBNET=$(aws ec2 describe-subnets --filters Name=default-for-az,Values=true "Name=availability-zone,Values=$AZ" --query 'Subnets[0].SubnetId' --output text)
  if OUT=$(aws ec2 run-instances --image-id "$AMI" --instance-type "$TYPE" --key-name ppa --security-group-ids "$SG" --subnet-id "$SUBNET" \
    --iam-instance-profile Name=ppa-ec2 --instance-initiated-shutdown-behavior terminate --metadata-options HttpTokens=required,HttpPutResponseHopLimit=2 \
    --block-device-mappings "DeviceName=/dev/sda1,Ebs={VolumeSize=$ROOT,VolumeType=gp3,Encrypted=true,DeleteOnTermination=true}" "DeviceName=/dev/sdf,Ebs={VolumeSize=$DISK,VolumeType=gp3,Encrypted=true,DeleteOnTermination=true}" \
    --tag-specifications "ResourceType=instance,Tags=$TAGS" "ResourceType=volume,Tags=$TAGS" \
    --user-data "file://$UD" --query 'Instances[0].InstanceId' --output text 2>&1); then IID=$OUT; break; fi
  case $OUT in *InsufficientInstanceCapacity*) echo "No $TYPE capacity in $AZ, trying the next zone" ;; *) echo "$OUT"; exit 1 ;; esac
done
[ -n "$IID" ] || { echo "No capacity in any zone"; exit 1; }
echo "$NAME $IID is billing now (image $AMI)"
aws ec2 wait instance-running --instance-ids "$IID"
wait_ready "$IID" 'cat /run/ppa-ready'

# Keep the two newest images; older ones only cost money.
if [ "$USE_EIP" = 1 ]; then
  for OLD in $(OURS 'reverse(sort_by(Images,&CreationDate))[2:].ImageId'); do
    SNAPS=$(aws ec2 describe-images --image-ids "$OLD" --query 'Images[0].BlockDeviceMappings[].Ebs.SnapshotId' --output text)
    aws ec2 deregister-image --image-id "$OLD" >/dev/null && for S in $SNAPS; do [ "$S" = None ] || aws ec2 delete-snapshot --snapshot-id "$S"; done
  done
fi
