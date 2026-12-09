#!/bin/zsh
# Keeps the SSH tunnel to the bake-off instance up. If the Mac's public IP changes, it moves the
# security group's single SSH rule to the new /32 (authorize new, revoke old), so inbound stays one IP only.
A=${AWS_DIR:?}
export AWS_PROFILE=personal AWS_REGION=us-east-1
SG=$(cat $A/sg_id)
TPID=""
while true; do
  IP=$(curl -s --max-time 10 https://checkip.amazonaws.com)
  if [[ -n $IP ]]; then
    CUR=$(aws ec2 describe-security-groups --group-ids $SG --query 'SecurityGroups[0].IpPermissions[0].IpRanges[].CidrIp' --output text)
    if [[ $CUR != "$IP/32" ]]; then
      echo "$(date -u +%FT%TZ) ip change: $CUR -> $IP/32"
      aws ec2 authorize-security-group-ingress --group-id $SG --ip-permissions "IpProtocol=tcp,FromPort=22,ToPort=22,IpRanges=[{CidrIp=$IP/32,Description=operator-mac}]" --tag-specifications 'ResourceType=security-group-rule,Tags=[{Key=Project,Value=memory-bakeoff}]' >/dev/null
      for c in ${=CUR}; do [[ $c != "$IP/32" ]] && aws ec2 revoke-security-group-ingress --group-id $SG --ip-permissions "IpProtocol=tcp,FromPort=22,ToPort=22,IpRanges=[{CidrIp=$c}]" >/dev/null; done
    fi
  fi
  if ! curl -s --max-time 10 -o /dev/null 127.0.0.1:19301/health; then
    [[ -n $TPID ]] && kill $TPID 2>/dev/null
    pkill -f "ssh -F $A/ssh_config -N" 2>/dev/null
    ssh -F $A/ssh_config -N -o ExitOnForwardFailure=yes -o ConnectTimeout=15 \
      -L 127.0.0.1:19301:127.0.0.1:9301 -L 127.0.0.1:19302:127.0.0.1:9302 -L 127.0.0.1:19303:127.0.0.1:9303 bk &
    TPID=$!
    echo "$(date -u +%FT%TZ) tunnel (re)started pid $TPID"
  fi
  sleep 60
done
