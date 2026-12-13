# Development Setup

How to run Find-a-Time on your own computer (macOS or Linux).

The app has three parts, all running locally:

```
browser (static pages on port 8080)  -->  Flask app (port 5001)  -->  DynamoDB Local (port 8000)
```

## Prerequisites

- **Python 3.10 or newer**: check with `python3 --version`
- **Java 17 or newer**: DynamoDB Local is a Java program. Check with `java -version`
  (on macOS: `brew install openjdk@21` if missing)
- **git**

## 1. Get the code and install it

```bash
# Start in the project-group-up repository root.

# Create a virtual environment (an isolated set of Python packages for this project)
python3 -m venv .venv
source .venv/bin/activate

# Install the libraries we use (Flask, boto3, gunicorn, pytest, moto)
pip install -r requirements.txt

# Install our own code as a package in "editable" mode (-e), so changes
# to files in src/ take effect without reinstalling
pip install -e .
```

Every new terminal needs `source .venv/bin/activate` before running the commands below.

## 2. Download DynamoDB Local (one time)

DynamoDB Local is a version of Amazon DynamoDB that runs on your computer. It is not
stored in this repo (it is ~65 MB), so download it into the project folder:

```bash
# -L follows redirects; tar -xz unpacks the .tar.gz archive here
curl -L https://d1ni2b6xgvw0s0.cloudfront.net/v2.x/dynamodb_local_latest.tar.gz | tar -xz
```

This creates `DynamoDBLocal.jar` and `DynamoDBLocal_lib/` (both are in `.gitignore`).

## 3. Start the database (terminal 1)

```bash
java -Djava.library.path=./DynamoDBLocal_lib -jar DynamoDBLocal.jar -sharedDb
```

- `-Djava.library.path=./DynamoDBLocal_lib`: where DynamoDB Local finds its native libraries
- `-sharedDb`: keep all data in one file, `shared-local-instance.db`, so it survives restarts

Leave this terminal open; it listens on port 8000. Stop it with **Ctrl+C**.

## 4. Create the table and load sample data (terminal 2)

```bash
source .venv/bin/activate

# boto3 requires credentials even though DynamoDB Local ignores them, so set placeholders
export APP_ENV=development
export DYNAMODB_ENDPOINT_URL=http://localhost:8000
export AWS_DEFAULT_REGION=us-east-1 EVENTS_TABLE_NAME=Events
export AWS_ACCESS_KEY_ID=local AWS_SECRET_ACCESS_KEY=local
unset AWS_SESSION_TOKEN CORS_ORIGINS

python scripts/create_table.py     # creates the "Events" table (safe to run again)
python scripts/seed_data.py        # loads the 4 sample events from scripts/sample_data.json
```

**Resetting the data** deletes every event in the selected local table and reloads
the four samples. Check the endpoint and table first. Save any data you need.
Even without `--reset`, seeding replaces events with matching sample IDs.
Table creation and seeding both refuse production mode.

```bash
python scripts/seed_data.py --reset
```

## 5. Run the app

In terminal 2, keep the environment from step 4.

```bash
python src/findatime/app.py
```

In another terminal, serve the static pages from the repository root.

```bash
python -m http.server 8080 --directory ui
```

Open <http://localhost:8080>. The pages use `ui/config.js` to call the API at
<http://localhost:5001>. Flask runs in debug mode, so it reloads when you save a file.
(Port 5001 is used because macOS's AirPlay Receiver often occupies port 5000.)

## 6. Run the tests

Tests empty the configured table before each storage test. Use a disposable
in-memory instance to keep your development data intact. In a new terminal run

```bash
java -Djava.library.path=./DynamoDBLocal_lib -jar DynamoDBLocal.jar -sharedDb -inMemory -port 18743
```

In a separate shell from the application run

```bash
source .venv/bin/activate
export APP_ENV=development DYNAMODB_ENDPOINT_URL=http://127.0.0.1:18743
export AWS_ACCESS_KEY_ID=local AWS_SECRET_ACCESS_KEY=local AWS_EC2_METADATA_DISABLED=true
export AWS_DEFAULT_REGION=us-east-1 EVENTS_TABLE_NAME=Events
unset AWS_SESSION_TOKEN CORS_ORIGINS
python scripts/create_table.py
python -m pytest
```

Use the same free port in both commands if 18743 is busy. Verify the in-memory
server started before running tests. Stop it with Ctrl+C to discard test data.

## Configuration

Set these variables before starting the process. Restart after changing them.

| Variable | Default | Purpose |
| --- | --- | --- |
| `APP_ENV` | `development` | Accepts only `development` or `production` |
| `DYNAMODB_ENDPOINT_URL` | `http://localhost:8000` | Development accepts HTTP on localhost or 127.0.0.1 with an optional port. Production ignores this variable. |
| `AWS_DEFAULT_REGION` | `us-east-1` | Region containing the production table |
| `EVENTS_TABLE_NAME` | `Events` | Existing table with a string partition key named `eventId` |
| `CORS_ORIGINS` | `http://localhost:8080,http://127.0.0.1:8080` in development, empty in production | Comma-separated browser origins including scheme and optional port, without paths or trailing slashes |

For production set `APP_ENV=production`, select the table and region, and set
`CORS_ORIGINS` to the actual S3 website origin. The API uses the regional
Amazon DynamoDB endpoint and ignores SDK endpoint overrides. Use a clean
environment without local dummy credentials. Boto3 uses its standard credential
chain, which can obtain temporary credentials from the EC2 IAM instance profile.
The instance needs access to describe the table for `/health`, scan and read
events, create events and update responses. Provision the table separately.
The same Python source runs in both environments.

## Project layout

```
src/findatime/
  app.py          Flask layer: JSON API and health endpoint
  app_logic.py    Business layer: validation and rules (FindATimeApp)
  db.py           Database layer: reads/writes DynamoDB (EventStorage)
  event_types.py  EventData and conversion to/from DynamoDB items
  settings.py     Environment configuration
ui/               Static pages and API configuration
scripts/          create_table.py, seed_data.py, sample_data.json
tests/            pytest tests
deploy/           EC2 user data script and systemd service files
```
