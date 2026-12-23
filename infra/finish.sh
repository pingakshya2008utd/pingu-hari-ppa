#!/usr/bin/env bash
# Save /data to S3 and the machine's setup as an image, verify both, then terminate.
# If either save fails, the machine keeps running.
cd "$(dirname "$0")"; . ./env.sh
ID=$(aws ec2 describe-addresses --allocation-ids "$EIP_ALLOC" --query 'Addresses[0].InstanceId' --output text)
case $ID in i-*) ;; *) echo "No machine is running."; exit 0 ;; esac
ssh -o ProxyCommand=none -o ServerAliveInterval=30 ppa sudo /usr/local/bin/ppa finish; RC=$?
[ $RC = 0 ] || [ $RC = 255 ] || { echo "Not saved, so the machine is still running."; exit $RC; }   # 255: the shutdown closed the connection
for _ in $(seq 1 60); do
  S=$(aws ec2 describe-instances --instance-ids "$ID" --query 'Reservations[0].Instances[0].State.Name' --output text)
  [ "$S" = terminated ] && { echo "Machine terminated."; exit 0; }; sleep 5
done
echo "Machine $ID is still $S; check it."; exit 1
