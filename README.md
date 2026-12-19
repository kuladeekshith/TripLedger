# TripLedger
Shared trip expense tracker. Run locally with `python server.py` and open http://localhost:8000.

## Railway
Deploy this repository using the Dockerfile. Attach a persistent volume at `/data`. Set `TRIP_DB=/data/trip.db` and `TRIP_ACCESS_CODE` to a strong private group password in Railway Variables before exposing the service. Generate a public HTTPS domain in Networking. Do not commit database files or passwords. Keep one replica for SQLite. All group members with the code can edit and delete records. Export CSV periodically. Hosting usage limits may apply.
