# Deployment

Find-a-Time runs on AWS as two CloudFormation stacks. One script creates both and
one script deletes both. Local development is in [development.md](development.md).

```
browser → S3 website (pages)
browser → load balancer :80 → EC2 instances :5001 (1 to 3) → DynamoDB
```

| Stack | Template | Creates |
| --- | --- | --- |
| `find-a-time-static` | `deploy/static.yaml` | S3 bucket with website hosting and a public read-only policy |
| `find-a-time-api` | `deploy/cloudformation.yaml` | `Events` table, security groups, launch template, target group, load balancer, Auto Scaling group (1 to 3) and a CPU scaling policy |

## Before you start

- AWS CLI v2, and an active Learner Lab session.
- Copy the credentials from **AWS Details** into `~/.aws/credentials`.
  Check them with `aws sts get-caller-identity`.
- The branch you deploy must be pushed to GitHub. Instances clone it when they start.

## Deploy

From the repository root:

```bash
./deploy/deploy.sh                       # deploys the main branch
./deploy/deploy.sh phase2-development    # or any other branch
```

The script:

1. Creates the website stack and reads the bucket name and website URL.
2. Finds the default VPC and its default subnets in us-east-1a and us-east-1b.
3. Creates the API stack. The website URL is passed in for CORS.
4. Uploads `ui/` to the bucket, then writes `config.js` with the load balancer address.

It prints the website URL and the API URL. New instances need a few minutes to install
before the load balancer marks them healthy. Running the script again is safe.
Unchanged stacks are skipped.

Keep the terminal open until the script finishes. Stopping it early leaves the pages
without `config.js`.

## Check it

```bash
curl http://<load balancer>/health      # {"status":"ok"}
curl http://<load balancer>/events
```

- EC2 → Target Groups → `find-a-time-target-group` → Targets shows the healthy instances.
- Open the website URL and create an event.

## What runs on each instance

The launch template clones the branch into `/opt/findatime`, exports the region, table
name and CORS origin, then runs `deploy/userdata.sh`. That script:

1. Installs Python 3.11 and creates a virtual environment.
2. Installs `requirements.txt` and the `findatime` package.
3. Writes `/etc/findatime.env` with `APP_ENV=production`.
4. Creates the `findatime` system user.
5. Installs and starts `deploy/findatime.service`: gunicorn with 4 workers on port 5001.

Startup output is in `/var/log/cloud-init-output.log`. Service logs:

```bash
journalctl -u findatime
```

SSH uses the Learner Lab key:

```bash
ssh -i labsuser.pem ec2-user@<instance public IP>
```

## Auto Scaling

The group keeps 1 to 3 instances across two Availability Zones. A target tracking policy
keeps average CPU near 50%. AWS creates two CloudWatch alarms for it:

- **AlarmHigh**: CPU above 50% for about 3 minutes adds an instance.
- **AlarmLow**: low CPU for about 15 minutes removes one.

To test it, send steady traffic to the API, for example:

```bash
hey -c 50 -z 30m "http://<load balancer>/events"
```

Watch the alarms in CloudWatch and the Activity tab of the Auto Scaling group.
Stop `hey` to let the group scale back in.

## Tear down

```bash
./deploy/teardown.sh
```

The script deletes the API stack, empties the bucket, deletes the website stack and
waits until both are gone. Deleting the API stack also deletes the `Events` table and
its data.

## Learner Lab notes

- When a session ends, instances stop. They start again with the next session, and the
  load balancer address stays the same.
- If the session ends while a stack is being created, the stack can end in
  `ROLLBACK_FAILED`. Run `./deploy/teardown.sh`, then deploy again.
- `ExpiredToken` or `InvalidClientTokenId` means the credentials changed. Copy them again.