# Google Cloud setup

How it runs:

1. **Cloud Scheduler** calls the planner function once a day at 00:05 local time.
2. The **planner** (a Cloud Run function, `plan_http` in `panchang_trigger/cloud.py`)
   reads Drik for yesterday, today and tomorrow, and queues one task per start
   time in the next 26 hours.
3. **Cloud Tasks** opens each trigger link at its start time, and the Alexa
   routine plays the song.

Commands are for Windows cmd, run from the repo folder. `^` continues a line.
Project: `mom-calender-516418`. Region: `us-central1`.

## 0. Values to fill in

Replace these everywhere below:

- `GEONAME_ID`: your location's GeoNames id, e.g. `1277333`
- `TZ`: its IANA timezone, e.g. `Asia/Kolkata`

## 1. Log in and pick the project

```bat
gcloud auth login
gcloud config set project mom-calender-516418
gcloud config set functions/region us-central1
```

Billing must be enabled on the project. In the console, set a budget alert of
about $1 under Billing > Budgets & alerts.

## 2. Turn on the services

```bat
gcloud services enable cloudfunctions.googleapis.com run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com cloudtasks.googleapis.com cloudscheduler.googleapis.com secretmanager.googleapis.com
```

## 3. Create the task queue

A failed trigger is retried at most 3 times within 5 minutes, so a song never
plays long after its start time.

```bat
gcloud tasks queues create panchang-triggers --location=us-central1 ^
  --max-attempts=3 --max-retry-duration=300s
```

## 4. Store the trigger links as a secret

Create `trigger-urls.json` in the repo folder (it is git-ignored). One entry per
timing; leave out any timing you don't want to fire:

```json
{
  "brahma_muhurta":  "https://www.virtualsmarthome.xyz/url_routine_trigger/activate.php?trigger=...",
  "abhijit":         "https://...",
  "amrit_kalam":     "https://...",
  "nishita_muhurta": "https://...",
  "rahu_kalam":      "https://..."
}
```

```bat
gcloud secrets create trigger-urls --data-file=trigger-urls.json
```

To change links later: `gcloud secrets versions add trigger-urls --data-file=trigger-urls.json`.

## 5. Create the service account the planner runs as

```bat
gcloud iam service-accounts create panchang-planner
gcloud projects add-iam-policy-binding mom-calender-516418 ^
  --member=serviceAccount:panchang-planner@mom-calender-516418.iam.gserviceaccount.com ^
  --role=roles/cloudtasks.enqueuer
gcloud tasks queues add-iam-policy-binding panchang-triggers --location=us-central1 ^
  --member=serviceAccount:panchang-planner@mom-calender-516418.iam.gserviceaccount.com ^
  --role=roles/cloudtasks.taskDeleter
gcloud secrets add-iam-policy-binding trigger-urls ^
  --member=serviceAccount:panchang-planner@mom-calender-516418.iam.gserviceaccount.com ^
  --role=roles/secretmanager.secretAccessor
```

## 6. Deploy the planner

```bat
gcloud functions deploy panchang-planner --gen2 --runtime=python313 ^
  --source=. --entry-point=plan_http --trigger-http --no-allow-unauthenticated ^
  --service-account=panchang-planner@mom-calender-516418.iam.gserviceaccount.com ^
  --memory=256Mi --max-instances=1 --timeout=120s ^
  --set-env-vars=GEONAME_ID=GEONAME_ID,TIMEZONE=TZ,TASKS_QUEUE=projects/mom-calender-516418/locations/us-central1/queues/panchang-triggers ^
  --set-secrets=TRIGGER_URLS=trigger-urls:latest

gcloud functions add-invoker-policy-binding panchang-planner ^
  --member=serviceAccount:panchang-planner@mom-calender-516418.iam.gserviceaccount.com

gcloud functions describe panchang-planner --format="value(serviceConfig.uri)"
```

The last command prints the function URL; it's `FUNCTION_URL` below.

## 7. Schedule it daily

```bat
gcloud scheduler jobs create http panchang-daily --location=us-central1 ^
  --schedule="5 0 * * *" --time-zone=TZ ^
  --uri=FUNCTION_URL --http-method=POST ^
  --oidc-service-account-email=panchang-planner@mom-calender-516418.iam.gserviceaccount.com ^
  --oidc-token-audience=FUNCTION_URL ^
  --attempt-deadline=120s --max-retry-attempts=3
```

## 8. Test

Run the daily job now, then check what it queued:

```bat
gcloud scheduler jobs run panchang-daily --location=us-central1
gcloud functions logs read panchang-planner --limit=30
gcloud tasks list --queue=panchang-triggers --location=us-central1
```

- The logs should end with `plan result: {'queued': [...]}`. An HTTP 403 or
  fetch error from drikpanchang.com means Drik is blocking Google's servers.
- The task list should show today's remaining start times (in UTC).
- Running the job again should report everything under `already_queued`.

To check Cloud Tasks can reach the trigger (plays immediately):

```bat
gcloud tasks create-http-task --queue=panchang-triggers --location=us-central1 ^
  --method=GET --url="PASTE_ONE_TRIGGER_LINK"
```

Then wait for one real start time and confirm the Echo plays.

**Stop any local `py main.py run`** once the cloud version is live, or the
song plays twice.

## Checking that triggers fired

Delivery logging is on for the queue (`--log-sampling-ratio=1.0`), so every
attempt to open a trigger link is logged with its result. Last 7 days:

```bat
gcloud logging read "resource.type=cloud_tasks_queue AND resource.labels.queue_id=panchang-triggers" ^
  --freshness=7d --format="table(timestamp.date(tz=LOCAL),jsonPayload.task.basename(),jsonPayload.attemptResponseLog.status)"
```

`OK` means virtualsmarthome accepted the trigger. Anything else (e.g. `UNAVAILABLE`,
`NOT_FOUND`) means that attempt failed; after 3 failures the task is dropped.

What the planner queued each night:

```bat
gcloud functions logs read panchang-planner --limit=200 | findstr /C:"plan result"
```

In the console: Logging > Logs Explorer, query
`resource.type="cloud_tasks_queue"`.

## Changing things later

- Code: rerun the deploy command in step 6.
- Location: rerun step 6 with the new values, and
  `gcloud scheduler jobs update http panchang-daily --location=us-central1 --time-zone=TZ`.
- Pause everything: `gcloud scheduler jobs pause panchang-daily --location=us-central1`
  and `gcloud tasks queues pause panchang-triggers --location=us-central1`.
