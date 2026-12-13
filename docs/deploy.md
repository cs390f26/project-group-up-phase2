# Phase 2 API deployment

**Pending** — AWS deployment, static website publication and load testing.
The following commands are for a future authorized lab session. Run them from
the Phase 2 repository root in Bash with AWS CLI v2 and an active Learner Lab
session. Local development still follows [development.md](development.md).

```text
Browser -> public ALB on HTTP 80 -> Gunicorn on TCP 5001 -> regional DynamoDB
```

The [template](../deploy/cloudformation.yaml) owns the API and database.
The website bucket is independent. This stack never creates or deletes it.
Once the API is healthy, a later step will configure the UI with the API URL,
publish ui/ separately to S3, verify browser CORS, and load-test scaling.
Use HTTP only for non-sensitive lab data. An HTTPS page cannot normally call
this HTTP API because browsers block mixed content.

## Prerequisites and parameters

- Use a lab-approved region, an existing VPC with DNS enabled and two public
  subnets in different Availability Zones. Use /27 or larger subnets with at
  least eight free addresses each. Both need an active 0.0.0.0/0 route to an
  attached Internet Gateway. Check network ACLs allow HTTP, API traffic,
  outbound HTTPS and return traffic on ephemeral ports. The launch template
  assigns public IPv4 addresses even if the subnet default is off. Default
  security group egress allows package downloads, GitHub, PyPI and DynamoDB.
- Confirm the lab allows CloudFormation, EC2, Auto Scaling, ALB, CloudWatch,
  SSM public parameter reads, DynamoDB and passing the existing profile role.
  The role needs DescribeTable, GetItem, Scan, PutItem and UpdateItem on the
  selected table. Check service-linked roles and lab quotas if creation fails.
  No IAM resources are defined here.
- Publish and review the Phase 2 revision before launch. It must be publicly
  readable without a token and include the managed installer and service.
  The selected code runs during root provisioning. Use a trusted full SHA
  for consistent scaling. The Step 4 revision alone lacks this installer.
- Choose an unused table name. CloudFormation cannot adopt an existing Events
  table through this deployment. Plan the exact S3 website origin in advance.

| Parameter | Value |
| --- | --- |
| VpcId | Required existing VPC |
| PublicSubnetA, PublicSubnetB | Required public subnets as described above |
| WebsiteOrigin | Required scheme and hostname only, no path or trailing slash |
| InstanceType | t3.micro, use a lab-approved x86_64 type |
| AmiId | SSM parameter name, default /aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64 |
| KeyName | Existing regional key pair, default vockey |
| InstanceProfileName | Existing profile name, default LabInstanceProfile |
| AdminCidr | Empty disables SSH. Optional administrator IPv4 address with /32 |
| RepositoryUrl | https://github.com/cs390f26/project-group-up-phase2.git |
| GitRef | phase2-development or full commit SHA |
| TableName | Events |

## Identify the VPC and verify routing

```bash
export AWS_DEFAULT_REGION=us-east-1
STACK=findatime-api
aws sts get-caller-identity
aws ec2 describe-vpcs --query 'Vpcs[].[VpcId,CidrBlock,IsDefault]' --output table
read -rp 'VPC ID: ' VPC
aws ec2 describe-vpc-attribute --vpc-id "$VPC" --attribute enableDnsSupport
aws ec2 describe-subnets --filters "Name=vpc-id,Values=$VPC" \
  --query 'Subnets[].[SubnetId,AvailabilityZone,CidrBlock,AvailableIpAddressCount]' --output table
aws ec2 describe-route-tables --filters "Name=vpc-id,Values=$VPC" \
  --query 'RouteTables[].{ID:RouteTableId,Associations:Associations[].[SubnetId,Main],Routes:Routes[].[DestinationCidrBlock,GatewayId,State]}'
aws ec2 describe-internet-gateways --filters "Name=attachment.vpc-id,Values=$VPC"
aws ec2 describe-key-pairs --key-names vockey
aws iam get-instance-profile --instance-profile-name LabInstanceProfile
```

Match each subnet to its explicit route table or the VPC main table if there
is no explicit association. Check for an active default route to the attached
igw before selecting the subnets. Public IP assignment alone is insufficient.

## Deploy the API and database

Run after the selected commit is available on public GitHub. Verify the local
checkout is clean and matches the published revision. The command uses the
template defaults for the repository, profile, AMI, key pair and instance type.

```bash
read -rp 'First public subnet ID: ' SUBNET_A
read -rp 'Second public subnet ID: ' SUBNET_B
read -rp 'S3 website origin including http://: ' ORIGIN
REF=$(git rev-parse HEAD)
aws cloudformation deploy \
  --stack-name "$STACK" \
  --template-file deploy/cloudformation.yaml \
  --parameter-overrides VpcId="$VPC" PublicSubnetA="$SUBNET_A" \
    PublicSubnetB="$SUBNET_B" WebsiteOrigin="$ORIGIN" GitRef="$REF" TableName=Events
```

For optional SSH, append AdminCidr with your own public IPv4 /32 to the
parameter overrides. Keep the matching key outside the repository.
A changed GitRef produces a launch template version and rolling replacement.
Moving a branch without changing a parameter does not trigger an update.

## Inspect outputs and verify readiness

Stack completion alone does not prove that cloud-init finished. Allow several
minutes and check both the targets and the API.

```bash
aws cloudformation describe-stacks --stack-name "$STACK" --query 'Stacks[0].Outputs' --output table
stack_output() {
  aws cloudformation describe-stacks --stack-name "$STACK" \
    --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue | [0]" --output text
}
API=$(stack_output ApiBaseUrl)
ASG=$(stack_output AutoScalingGroupName)
TG=$(stack_output TargetGroupArn)
echo "$API"
ALB=$(aws cloudformation describe-stack-resource --stack-name "$STACK" \
  --logical-resource-id ApiLoadBalancer --query StackResourceDetail.PhysicalResourceId --output text)
aws elbv2 describe-load-balancers --load-balancer-arns "$ALB"
aws elbv2 describe-listeners --load-balancer-arn "$ALB"
aws elbv2 describe-target-health --target-group-arn "$TG"
aws autoscaling describe-auto-scaling-groups --auto-scaling-group-names "$ASG"
aws autoscaling describe-policies --auto-scaling-group-name "$ASG"
curl -i -H "Origin: $ORIGIN" "$API/health"
```

Expect healthy targets, HTTP 200, `{"status":"ok"}` and the configured origin
in Access-Control-Allow-Origin. The endpoint checks DynamoDB table status.
The group starts with one instance, scales from one to three at 50% average
CPU and uses detailed monitoring. Warm-up and ELB health grace are each 300
seconds. One instance provides no redundancy during a failure.

## Diagnose startup

```bash
aws cloudformation describe-stack-events --stack-name "$STACK" --max-items 25
aws autoscaling describe-scaling-activities --auto-scaling-group-name "$ASG" --max-items 10
aws ec2 describe-instances --filters "Name=tag:aws:autoscaling:groupName,Values=$ASG" \
  --query 'Reservations[].Instances[].[InstanceId,PublicIpAddress,State.Name]' --output table
read -rp 'Instance ID: ' INSTANCE
aws ec2 get-console-output --instance-id "$INSTANCE" --latest --query Output --output text
```

Use Session Manager if the lab profile permits it, or SSH as ec2-user if
AdminCidr was enabled. On the instance run

```bash
sudo cloud-init status --long
sudo tail -n 120 /var/log/cloud-init-output.log
sudo systemctl status findatime.service --no-pager
sudo journalctl -u findatime.service -b -n 100 --no-pager
curl -i http://127.0.0.1:5001/health
```

The template installs Git and checks out GitRef once under /opt/findatime.
It checks the managed installer marker before executing the checkout's
[userdata.sh](../deploy/userdata.sh). This avoids duplicating the installer
and prevents running the old monolith script. Keep the marker in place.
The script installs Python 3.11 and the project from pyproject.toml in a
virtual environment, writes /etc/findatime.env and starts two non-root
Gunicorn workers. All instances receive APP_ENV=production, AWS_DEFAULT_REGION,
EVENTS_TABLE_NAME and CORS_ORIGINS. CloudFormation creates the table first.
No instance seeds data or starts a local database or website.

For download failures check public repository visibility, revision, DNS,
routes and outbound connectivity. For worker failures check the journal,
profile permissions, table name and region. If local health succeeds but
targets fail, check the ALB security group source, TCP 5001 and subnet ACLs.

## Tear down

**Deleting this stack permanently deletes its DynamoDB table and all event
data.** Save any needed data first. Verify the account, region and stack.
The independent S3 website remains and may continue incurring charges.

```bash
aws cloudformation delete-stack --stack-name "$STACK"
aws cloudformation wait stack-delete-complete --stack-name "$STACK"
```
