#!/bin/bash
# Launch the single g6e.xlarge for the memory bake-off (AWS profile personal only).
cd "$(dirname "$0")"
export AWS_PROFILE=personal AWS_REGION=us-east-1
for AZ in us-east-1a us-east-1b us-east-1c us-east-1d; do
  SUB=$(aws ec2 describe-subnets --filters Name=vpc-id,Values=${VPC_ID:?} Name=availability-zone,Values=$AZ Name=default-for-az,Values=true --query 'Subnets[0].SubnetId' --output text)
  OUT=$(aws ec2 run-instances --image-id ami-0d7d1e00beef8ae85 --instance-type g6e.xlarge --key-name memory-bakeoff-r7 \
    --security-group-ids "$(cat sg_id)" --subnet-id "$SUB" --associate-public-ip-address \
    --instance-initiated-shutdown-behavior terminate --metadata-options HttpTokens=required,HttpEndpoint=enabled \
    --block-device-mappings 'DeviceName=/dev/sda1,Ebs={VolumeSize=200,VolumeType=gp3,Encrypted=true,DeleteOnTermination=true}' \
    --user-data file://userdata.sh \
    --tag-specifications 'ResourceType=instance,Tags=[{Key=Project,Value=memory-bakeoff},{Key=Name,Value=memory-bakeoff-r7}]' \
      'ResourceType=volume,Tags=[{Key=Project,Value=memory-bakeoff}]' 'ResourceType=network-interface,Tags=[{Key=Project,Value=memory-bakeoff}]' \
    --query 'Instances[0].InstanceId' --output text 2>&1) && { echo "$AZ $OUT"; echo "$OUT" > instance_id; date -u +%s > launch_epoch; exit 0; } || echo "$AZ failed: $OUT"
done
exit 1
