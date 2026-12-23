# Copy to env.sh and fill in. env.sh is not committed. Sourced by the infra scripts.
export AWS_PROFILE=ppa AWS_REGION=us-east-1 AWS_PAGER=""
unset AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN
export BUCKET=YOUR_BUCKET SG=sg-XXXX EIP_ALLOC=eipalloc-XXXX EIP=YOUR_ELASTIC_IP
export DEFAULT_MACHINE=ppa-cpu   # what connecting to "ppa" starts
