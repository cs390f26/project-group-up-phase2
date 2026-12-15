# Find-a-Time

A scheduling poll app for finding a meeting time that works for a group.

One person creates an event with 2–6 candidate time slots ("None of these work for me" is
added automatically). Others enter their name and check every slot that works for them.
The results page shows how many people picked each slot, who they are, and highlights the
best time.

## Screens

1. **Events list** (`index.html`): all events, newest first, with response counts
2. **Create event** (`create_event.html`)
3. **Respond** (`respond.html?id=<id>`): enter your name and pick time slots
4. **Results** (`results.html?id=<id>`): tallies, names, and the best time

## Architecture

```
browser (pages from S3) → load balancer → Flask API on EC2 (1 to 3) → Amazon DynamoDB
```

- **Pages** (`ui/`): static files in an S3 bucket. `config.js` holds the API address.
- **Flask layer** (`app.py`): JSON API, CORS and health endpoint
- **Business layer** (`app_logic.py`): validation and rules
- **Database layer** (`db.py`, `event_types.py`): reads and writes DynamoDB

On AWS, gunicorn runs the API on each instance in an Auto Scaling group behind an
Application Load Balancer. The instances reach DynamoDB through their instance role.
Locally, the same code uses DynamoDB Local. See [architecture](docs/architecture.md).

## Tech stack

Python 3.11 · Flask · flask-cors · boto3 · gunicorn · Amazon DynamoDB · S3 ·
CloudFormation · EC2 Auto Scaling · pytest · GitHub Actions

## Docs

- [Architecture](docs/architecture.md): client side, server side and the layers
- [Development setup](docs/development.md): run it on your own computer
- [Deployment](docs/deploy.md): deploy to AWS with `deploy/deploy.sh`
- [Team process](docs/process.md)
