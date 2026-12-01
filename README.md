# calendar_events

Fires an action (e.g. an Alexa routine that plays a Spotify song on an Echo Show)
at the start of selected muhurtas from Drik Panchang's Dainik Panchang for a
chosen location: Brahma Muhurta, Abhijit, Amrit Kalam, Nishita Muhurta, Rahu Kalam.

## How it works

1. Fetches the Drik day-panchang pages for yesterday, today and tomorrow
   (3 requests per refresh, refreshed every 6 h). Yesterday's page is needed
   because an after-midnight Amrit Kalam appears only there.
2. Parses the timings and cross-checks the sunrise-based ones (Rahu Kalam,
   Abhijit, Nishita, Brahma) against the standard rules, logging any mismatch.
3. Sleeps until each start time and runs the configured action once.
   Fired events are recorded in `fired_events.json`, so a restart doesn't
   repeat them. An event missed by more than 2 minutes is skipped.

Drik convention notes: Abhijit is listed as "None" on Wednesdays, and Amrit
Kalam can occur 0, 1 or 2 times in a day.

## Alexa wiring (planned path)

`webhook` action -> URL Routine Trigger (virtualsmarthome.xyz) -> Alexa routine
"When <trigger> is pressed -> play <song> on Spotify on Echo Show". This needs
one trigger and one routine per timing.

## Usage

```bash
pip install -r requirements.txt
cp config.example.toml config.toml   # set geoname_id + timezone
python main.py show                  # today's parsed timings
python main.py upcoming              # what would fire in the next ~30 h
python main.py fire rahu_kalam       # test one action now
python main.py run                   # long-running scheduler
python -m pytest -q
```

## Google Cloud deployment

See [cloud/SETUP.md](cloud/SETUP.md): a daily Cloud Scheduler job runs a planner function that queues one Cloud Tasks task per start time.
