# Architecture Design

Find-a-Time is split into a client that runs in the browser and a JSON API that
runs on EC2 behind an Application Load Balancer. Events are stored in Amazon
DynamoDB.

```
Browser (pages from S3)  --HTTP 80-->  Load balancer  --HTTP 5001-->  Flask API on EC2 (1 to 3)  --HTTPS-->  DynamoDB
```

## Client side

The pages in `ui/` are static files served from an S3 bucket. The browser runs
all of the page logic:

- Loads `config.js`, which holds `DEPLOY_URL`, the address of the API.
- Calls the API with `fetch` and builds each page from the JSON response.
- Inserts user text with `textContent`, never as HTML.
- Converts the chosen dates and times to UTC ISO strings, and writes each slot
  label in the creator's local time.
- Checks the form before sending it: a title, 2 to 6 slots, end after start,
  no duplicate slots, a responder name, at least one slot selected.
- Keeps "None of these work for me" and the real slots mutually exclusive.
- Moves between pages with the event id in the URL (`respond.html?id=...`).

These checks only improve the user experience. The server does not trust them.

## Server side

The Flask API owns every rule and all of the data:

- Validates every request again, because requests can come from anywhere,
  not only from our pages.
- Creates event ids and `createdAt` timestamps, and adds the fallback slot.
- Records responses with one atomic DynamoDB update, so concurrent votes on
  different instances are never lost.
- Computes tallies, the attendee count and the winning slot(s).
- Sorts the event list newest first.
- Reports its health at `/health`, which also checks the Events table.

## Separation of delivery mechanisms from the application

The server is built in layers. Only the outer layers know about HTTP or the
database.

| Layer | File | Responsibility | Knows about |
| --- | --- | --- | --- |
| HTTP | `app.py` | Routes, JSON parsing, status codes, CORS, request size limit | Flask, the application layer |
| Application | `app_logic.py` | Business rules in `FindATimeApp` | The storage object it is given |
| Data model | `event_types.py` | `EventData`, the view types, conversion to and from DynamoDB items | Plain Python only |
| Database | `db.py` | Reads and writes the Events table in `EventStorage` | boto3, DynamoDB |
| Configuration | `settings.py` | Table name, region, endpoint and CORS origins from environment variables | Environment only |

How the layers stay separate:

- `app.py` contains no rules. It turns a request into a call such as
  `create_event(title, notes, time_slots)` and turns the result or the error
  into JSON and a status code (`ValidationError` to 400, `NotFoundError` to
  404, `ServiceUnavailableError` to 503).
- `FindATimeApp` never sees a request or a boto3 call. It receives a storage
  object when it is created, and `create_app()` receives a `FindATimeApp`.
  The tests use this to swap in a missing table or a synchronized storage
  object.
- `EventStorage` turns boto3 failures into `DatabaseUnavailableError`, so no
  AWS exception reaches the other layers. The application layer translates
  that error into `ServiceUnavailableError` for the HTTP layer.
- `settings.py` selects DynamoDB Local in development and Amazon DynamoDB in
  production. The same code runs in both, with no change.

The tests follow the same layers: `test_event_types.py` needs no database,
`test_app_logic.py` calls the rules without HTTP, and `test_api.py` goes
through Flask's test client.
