#!/bin/bash
# SSH ProxyCommand for "Host ppa": connects to the machine, offering to start it if it isn't running.
# Always asks before starting, so a VS Code window that reconnects by itself can't restart billing.
export PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin
cd "$(dirname "$0")" || exit 1; . ./env.sh
MACHINE=${DEFAULT_MACHINE:-ppa-cpu}; DIR=~/.cache/ppa; LOG=$DIR/start.log; LOCK=$DIR/lock; SNOOZE=$DIR/declined; mkdir -p "$DIR"
say() { echo "ppa: $*" >&2; }
open22() { nc -z -G 4 "$EIP" 22 >/dev/null 2>&1; }
go() { exec nc "$EIP" 22; }
ask() {  # message, action button. No answer within 2 minutes means no.
  /usr/bin/osascript - "$1" "$2" 2>/dev/null <<'AS' | grep -q '^yes$'
on run a
  activate
  set r to display dialog (item 1 of a) with title "PPA machine" buttons {"Cancel", item 2 of a} default button 2 cancel button 1 giving up after 120
  if gave up of r then return "no"
  return "yes"
end run
AS
}
decline() { touch "$SNOOZE"; say "$1"; exit 1; }

open22 && go
[ -n "$(find "$SNOOZE" -mmin -2 2>/dev/null)" ] && { say "not running; you chose not to start it. Try again in 2 minutes."; exit 1; }
if ! mkdir "$LOCK" 2>/dev/null; then
  if kill -0 "$(cat "$LOCK/pid" 2>/dev/null)" 2>/dev/null; then   # another connection is already starting it
    while [ -d "$LOCK" ]; do sleep 2; done
    open22 && go; exit 1
  fi
  rm -rf "$LOCK"; mkdir "$LOCK" 2>/dev/null || exit 1
fi
echo $$ > "$LOCK/pid"; trap 'rm -rf "$LOCK"' EXIT

if ! aws sts get-caller-identity >/dev/null 2>&1; then
  ask "Your AWS login has expired. Log in again in the browser?" "Log in" || decline "AWS login expired"
  aws login --profile ppa --region us-east-1 </dev/null >"$LOG" 2>&1 & P=$!
  for _ in $(seq 1 100); do kill -0 $P 2>/dev/null || break; sleep 3; done; kill $P 2>/dev/null
  aws sts get-caller-identity >/dev/null 2>&1 || decline "AWS login did not finish. Run: aws login --profile ppa --region us-east-1"
fi
ME=$(curl -sf -m 10 https://checkip.amazonaws.com)
if [ -n "$ME" ] && ! aws ec2 describe-security-groups --group-ids "$SG" --query 'SecurityGroups[0].IpPermissions[].IpRanges[].CidrIp' --output text | tr '\t' '\n' | grep -qxF "$ME/32"; then
  ask "You are on a new network ($ME). Allow SSH to the machine from here?" "Allow" || decline "this network is not allowed"
  aws ec2 authorize-security-group-ingress --group-id "$SG" --protocol tcp --port 22 --cidr "$ME/32" >/dev/null || exit 1
  open22 && { rm -rf "$LOCK"; go; }
fi
while :; do
STATE=$(aws ec2 describe-instances --filters Name=tag:Project,Values=ppa-predictor Name=tag:Name,Values=ppa-cpu,ppa-dev,ppa-label,ppa-train Name=instance-state-name,Values=pending,running,stopped,stopping --query 'Reservations[].Instances[].State.Name' --output text)
case $STATE in
  running|pending) say "machine is starting" ;;
  *) case $MACHINE in ppa-cpu) COST='$0.93';; ppa-dev) COST='$2.01';; ppa-train) COST='$4.53';; ppa-label) COST='$6.57';; esac
     ask "No machine is running. Start $MACHINE? It costs about $COST an hour until it is shut down. This takes a few minutes." "Start" || decline "not started" ;;
esac
say "starting $MACHINE; progress is in $LOG"
./start.sh "$MACHINE" >"$LOG" 2>&1 </dev/null; RC=$?
[ $RC = 0 ] && break
[ $RC = 3 ] && continue   # it was shutting down; ask before starting a new one
MSG=$(tail -3 "$LOG"); say "$MSG"; ask "The machine did not start properly: $MSG" "OK"; exit 1
done
rm -rf "$LOCK"; go
